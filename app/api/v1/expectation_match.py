"""Expectation Match API routes (authenticated freelancer + public expiring client link).

Zero destructive DB migrations: persists session snapshots cleanly in `audit_events`
with `entity_type = "expectation_match_session"`.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_workspace
from app.api.v1.frontend_adapter import (
    _build_brief_data,
    _build_decisions_workspace,
    _project_meta,
    _resolve_project,
)
from app.db.base import utcnow
from app.db.session import get_db
from app.errors import AppError
from app.models.entities import AuditEvent
from app.services import audit as audit_service
from app.services.expectation_match import (
    MAX_ALIGNMENT_QUESTIONS,
    compute_expiry_iso,
    ensure_universal_options,
    generate_share_token,
    hash_token,
    is_expired,
    serialize_session_view,
)
from app.services.question_sections import enrich_question_pack_with_sections
from app.services.workspace import WorkspaceContext

router = APIRouter(tags=["expectation-match"])

ENTITY_TYPE = "expectation_match_session"
ACTION_STATE = "expectation_match_state"


class AlignmentOptionIn(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    label: str = Field(min_length=1, max_length=200)


class AlignmentQuestionIn(BaseModel):
    code: str = Field(default="Q-01", max_length=24)
    question: str = Field(min_length=3, max_length=500)
    options: list[AlignmentOptionIn] = Field(min_length=1, max_length=8)


class AlignmentCreateIn(BaseModel):
    questions: list[AlignmentQuestionIn] | None = Field(
        default=None, max_length=MAX_ALIGNMENT_QUESTIONS
    )
    question_ids: list[str] | None = Field(default=None, max_length=MAX_ALIGNMENT_QUESTIONS)
    expires_in_hours: int = Field(default=72, ge=1, le=24 * 30)


class AlignmentAnswerItem(BaseModel):
    question_id: str
    choice_key: str = Field(min_length=1, max_length=80)
    free_text: str = Field(default="", max_length=500)


class AlignmentAnswersSubmitIn(BaseModel):
    answers: list[AlignmentAnswerItem] = Field(min_length=1, max_length=MAX_ALIGNMENT_QUESTIONS)


class AlignmentResolutionIn(BaseModel):
    question_id: str
    resolution_text: str = Field(min_length=2, max_length=1000)


def _error(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"code": code, "message": message})


def _latest_session_for_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> dict[str, Any] | None:
    row = db.execute(
        select(AuditEvent)
        .where(
            AuditEvent.owner_id == owner_id,
            AuditEvent.project_id == project_id,
            AuditEvent.entity_type == ENTITY_TYPE,
            AuditEvent.action == ACTION_STATE,
        )
        .order_by(AuditEvent.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if row is None or not isinstance(row.metadata_json, dict):
        return None
    return dict(row.metadata_json)


def _token_entity_id(token_hash: str) -> uuid.UUID:
    """Deterministic UUID derived from token SHA-256 for indexed AuditEvent.entity_id lookup."""
    return uuid.uuid5(uuid.NAMESPACE_URL, f"scopepilot:align:{token_hash}")


def _find_session_by_token(
    db: Session,
    raw_token: str,
) -> tuple[uuid.UUID, uuid.UUID, dict[str, Any]] | None:
    target_hash = hash_token(raw_token)
    indexed_id = _token_entity_id(target_hash)
    row = db.execute(
        select(AuditEvent)
        .where(
            AuditEvent.entity_type == ENTITY_TYPE,
            AuditEvent.entity_id == indexed_id,
            AuditEvent.action == ACTION_STATE,
        )
        .order_by(AuditEvent.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if row is not None and row.project_id is not None and isinstance(row.metadata_json, dict):
        if row.metadata_json.get("token_hash") == target_hash:
            return row.owner_id, row.project_id, dict(row.metadata_json)
    return None


def _save_session(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    session: dict[str, Any],
) -> None:
    # NEVER persist raw_token in storage — keep only SHA-256 token_hash.
    persisted = {k: v for k, v in session.items() if k != "raw_token"}
    token_hash = str(persisted.get("token_hash") or "")
    entity_id = (
        _token_entity_id(token_hash) if token_hash else uuid.UUID(persisted["session_id"])
    )
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type=ENTITY_TYPE,
        entity_id=entity_id,
        action=ACTION_STATE,
        metadata=persisted,
    )
    db.commit()


# ---------- Authenticated Freelancer Endpoints ----------


_DEDUP_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "will", "should",
    "would", "could", "can", "are", "was", "were", "what", "which", "how",
    "who", "does", "you", "your", "our", "their", "clarify", "confirm",
}


def _dedupe_question_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    seen_norms: set[str] = set()
    seen_tokens: list[set[str]] = []
    for row in rows:
        raw_q = str(row.get("question") or "").strip().lower()
        norm_q = " ".join(re.sub(r"[^a-z0-9\s]", "", raw_q).split())
        if not norm_q or norm_q in seen_norms:
            continue
        tokens = {t for t in norm_q.split() if len(t) >= 3 and t not in _DEDUP_STOPWORDS}
        is_dup = False
        if len(tokens) >= 3:
            for prev in seen_tokens:
                union = tokens | prev
                if union and (len(tokens & prev) / len(union)) >= 0.72:
                    is_dup = True
                    break
        if is_dup:
            continue
        seen_norms.add(norm_q)
        if len(tokens) >= 3:
            seen_tokens.append(tokens)
        deduped.append(row)
    return deduped


def _build_question_pack(
    db: Session,
    owner_id: uuid.UUID,
    project: Any,
) -> list[dict[str, Any]]:
    dec_ws = _build_decisions_workspace(db, owner_id, project)
    brief = _build_brief_data(db, owner_id, project, decisions_ws=dec_ws)
    raw_rows: list[dict[str, Any]] = []

    for idx, d in enumerate(dec_ws["decisions"], start=1):
        if d.get("review_state") in {"answered", "dismissed", "not_applicable"}:
            continue
        raw_rows.append(
            {
                "id": str(d["id"]),
                "code": str(d.get("code") or f"D-0{idx}"),
                "group": "must_answer",
                "question": str(d["question"]),
                "why_it_matters": str(d.get("why_it_matters") or ""),
                "options": [
                    {"key": str(o.get("key") or f"opt_{i}"), "label": str(o.get("label") or "")}
                    for i, o in enumerate(d.get("options") or [], start=1)
                ],
                "version": int(d.get("row_version") or 1),
            }
        )

    for cf in brief.get("contradictions") or []:
        raw_rows.append(
            {
                "id": str(cf["id"]),
                "code": str(cf.get("code") or "C-01"),
                "group": "conflict",
                "question": f"Please resolve conflict: {cf['statement']}",
                "why_it_matters": str(cf.get("note") or ""),
                "options": [
                    {"key": "option_a", "label": "Keep the first requirement"},
                    {"key": "option_b", "label": "Keep the second requirement"},
                ],
                "version": 1,
            }
        )

    open_qs = [
        *(brief.get("unresolved_questions") or []),
        *(brief.get("deferred_open_questions") or []),
    ]
    for q in open_qs:
        if q.get("kind") == "decision":
            continue
        raw_rows.append(
            {
                "id": str(q["id"]),
                "code": str(q.get("code") or "E-01"),
                "group": "can_confirm_later",
                "question": str(q["question"]),
                "why_it_matters": str(q.get("why_it_matters") or ""),
                "options": [
                    {"key": "include_in_mvp", "label": "Include in MVP"},
                    {"key": "defer_later", "label": "Defer to later phase"},
                ],
                "version": 1,
            }
        )

    deduped = _dedupe_question_rows(raw_rows)
    for idx, row in enumerate(deduped):
        row["wave"] = (idx // MAX_ALIGNMENT_QUESTIONS) + 1
    return deduped


@router.get("/requests/{request_id}/alignment/question-pack")
def get_alignment_question_pack(
    request_id: str,
    ws: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Any:
    owner_id = ws.user.id
    try:
        project = _resolve_project(db, owner_id, request_id)
    except AppError as exc:
        return _error(exc.status_code, exc.code, exc.message)
    if project is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "Project request not found.")

    pack_raw = _build_question_pack(db, owner_id, project)
    pack, sections, gates = enrich_question_pack_with_sections(pack_raw)
    counts = {
        "total": len(pack),
        "must_answer": sum(1 for r in pack if r["group"] == "must_answer"),
        "conflict": sum(1 for r in pack if r["group"] == "conflict"),
        "can_confirm_later": sum(1 for r in pack if r["group"] == "can_confirm_later"),
        "waves": max((r["wave"] for r in pack), default=0),
    }
    return {
        "questions": pack,
        "sections": sections,
        "gates": gates,
        "counts": counts,
        "wave_size": MAX_ALIGNMENT_QUESTIONS,
    }


@router.get("/requests/{request_id}/alignment")
def get_alignment_session(
    request_id: str,
    ws: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Any:
    owner_id = ws.user.id
    try:
        project = _resolve_project(db, owner_id, request_id)
    except AppError as exc:
        return _error(exc.status_code, exc.code, exc.message)
    if project is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "Project request not found.")

    session = _latest_session_for_project(db, owner_id=owner_id, project_id=project.id)
    if session is None:
        return {"session": None}
    return {"session": serialize_session_view(session, viewer="freelancer")}


@router.post("/requests/{request_id}/alignment", status_code=status.HTTP_201_CREATED)
def create_alignment_session(
    request_id: str,
    payload: AlignmentCreateIn,
    ws: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Any:
    owner_id = ws.user.id
    try:
        project = _resolve_project(db, owner_id, request_id)
    except AppError as exc:
        return _error(exc.status_code, exc.code, exc.message)
    if project is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "Project request not found.")

    meta = _project_meta(db, owner_id, project.id)
    questions: list[dict[str, Any]] = []

    if payload.questions:
        for idx, q in enumerate(payload.questions[:MAX_ALIGNMENT_QUESTIONS], start=1):
            opts = ensure_universal_options([o.model_dump() for o in q.options])
            questions.append(
                {
                    "id": str(uuid.uuid4()),
                    "code": q.code or f"Q-0{idx}",
                    "question": q.question.strip(),
                    "options": opts,
                    "version": 1,
                }
            )
    elif payload.question_ids:
        pack = _build_question_pack(db, owner_id, project)
        wanted = set(payload.question_ids[:MAX_ALIGNMENT_QUESTIONS])
        picked = [r for r in pack if r["id"] in wanted][:MAX_ALIGNMENT_QUESTIONS]
        for r in picked:
            opts = ensure_universal_options(r.get("options") or [])
            questions.append(
                {
                    "id": str(r["id"]),
                    "code": str(r["code"]),
                    "question": str(r["question"]),
                    "options": opts,
                    "version": int(r.get("version") or 1),
                }
            )
    else:
        dec_ws = _build_decisions_workspace(db, owner_id, project)
        candidates = [d for d in dec_ws["decisions"] if d.get("options")][:MAX_ALIGNMENT_QUESTIONS]
        for idx, d in enumerate(candidates, start=1):
            opts = ensure_universal_options(
                [
                    {"key": str(o.get("key") or f"opt_{i}"), "label": str(o.get("label") or "")}
                    for i, o in enumerate(d.get("options") or [], start=1)
                ]
            )
            questions.append(
                {
                    "id": str(d["id"]),
                    "code": str(d.get("code") or f"D-0{idx}"),
                    "question": str(d["question"]),
                    "options": opts,
                    "version": int(d.get("row_version") or 1),
                }
            )

    if not questions:
        return _error(
            status.HTTP_409_CONFLICT,
            "no_questions_available",
            "Create or review at least one decision before starting Expectation Match.",
        )

    raw_token, token_hash = generate_share_token()
    session_id = str(uuid.uuid4())
    session: dict[str, Any] = {
        "session_id": session_id,
        "project_title": project.title,
        "client_name": meta.get("client_name") or "Client",
        "token_hash": token_hash,
        "created_at": utcnow().isoformat(),
        "expires_at": compute_expiry_iso(payload.expires_in_hours),
        "questions": questions,
        "freelancer_answers": {},
        "client_answers": {},
        "resolutions": {},
        "freelancer_submitted": False,
        "client_submitted": False,
    }
    _save_session(db, owner_id=owner_id, project_id=project.id, session=session)
    # Return raw share_path strictly once on creation; never stored in DB.
    return {"session": serialize_session_view({**session, "raw_token": raw_token}, viewer="freelancer")}


def _validate_answer_submissions(
    session: dict[str, Any],
    answers: list[AlignmentAnswerIn],
) -> tuple[dict[str, dict[str, str]] | None, JSONResponse | None]:
    """Validate question IDs and choice keys against the session schema."""
    questions = session.get("questions") or []
    allowed_by_qid: dict[str, set[str]] = {
        str(q["id"]): {str(o.get("key") or "").strip() for o in (q.get("options") or [])}
        for q in questions
    }
    normalized: dict[str, dict[str, str]] = {}
    for item in answers:
        if item.question_id not in allowed_by_qid:
            return None, _error(
                status.HTTP_400_BAD_REQUEST,
                "invalid_question",
                f"Question '{item.question_id}' does not belong to this alignment session.",
            )
        choice_key = item.choice_key.strip()
        if choice_key not in allowed_by_qid[item.question_id]:
            return None, _error(
                status.HTTP_400_BAD_REQUEST,
                "invalid_option",
                f"Choice '{choice_key}' is not a valid option for question '{item.question_id}'.",
            )
        normalized[item.question_id] = {
            "choice_key": choice_key,
            "free_text": item.free_text.strip(),
        }
    return normalized, None


def _answers_match_existing(
    existing: dict[str, dict[str, Any]],
    incoming: dict[str, dict[str, str]],
) -> bool:
    """Return True if incoming submission is an exact idempotent retry of stored answers."""
    if not existing:
        return False
    for qid, inc in incoming.items():
        prev = existing.get(qid)
        if not prev:
            return False
        if (
            str(prev.get("choice_key") or "").strip() != inc["choice_key"]
            or str(prev.get("free_text") or "").strip() != inc["free_text"]
        ):
            return False
    return True


@router.post("/requests/{request_id}/alignment/freelancer-answers")
def submit_freelancer_alignment_answers(
    request_id: str,
    payload: AlignmentAnswersSubmitIn,
    ws: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Any:
    owner_id = ws.user.id
    try:
        project = _resolve_project(db, owner_id, request_id)
    except AppError as exc:
        return _error(exc.status_code, exc.code, exc.message)
    if project is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "Project request not found.")

    session = _latest_session_for_project(db, owner_id=owner_id, project_id=project.id)
    if session is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "No active alignment session.")
    if is_expired(str(session.get("expires_at") or "")):
        return _error(status.HTTP_410_GONE, "link_expired", "Alignment session has expired.")

    incoming, err = _validate_answer_submissions(session, payload.answers)
    if err is not None:
        return err
    assert incoming is not None

    valid_qids = {str(q["id"]) for q in session.get("questions") or []}
    f_answers = dict(session.get("freelancer_answers") or {})

    # Once submitted, allow exact idempotent retries but block silent overwrites.
    if session.get("freelancer_submitted"):
        if _answers_match_existing(f_answers, incoming):
            return {"session": serialize_session_view(session, viewer="freelancer")}
        return _error(
            status.HTTP_409_CONFLICT,
            "answers_locked",
            "Submitted freelancer answers are locked and cannot be overwritten.",
        )

    now_iso = utcnow().isoformat()
    for qid, ans in incoming.items():
        f_answers[qid] = {**ans, "submitted_at": now_iso}
    session["freelancer_answers"] = f_answers
    session["freelancer_submitted"] = len(f_answers) >= len(valid_qids)
    _save_session(db, owner_id=owner_id, project_id=project.id, session=session)
    return {"session": serialize_session_view(session, viewer="freelancer")}


@router.post("/requests/{request_id}/alignment/resolve")
def freelancer_resolve_mismatch(
    request_id: str,
    payload: AlignmentResolutionIn,
    ws: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Any:
    owner_id = ws.user.id
    try:
        project = _resolve_project(db, owner_id, request_id)
    except AppError as exc:
        return _error(exc.status_code, exc.code, exc.message)
    if project is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "Project request not found.")

    session = _latest_session_for_project(db, owner_id=owner_id, project_id=project.id)
    if session is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "No active alignment session.")
    if is_expired(str(session.get("expires_at") or "")):
        return _error(status.HTTP_410_GONE, "link_expired", "Alignment session has expired.")
    if not (session.get("freelancer_submitted") and session.get("client_submitted")):
        return _error(
            status.HTTP_409_CONFLICT,
            "answers_sealed",
            "Both sides must submit independent answers before resolving mismatches.",
        )
    valid_qids = {str(q["id"]) for q in session.get("questions") or []}
    if payload.question_id not in valid_qids:
        return _error(
            status.HTTP_400_BAD_REQUEST,
            "invalid_question",
            f"Question '{payload.question_id}' does not belong to this alignment session.",
        )

    resolutions = dict(session.get("resolutions") or {})
    prev = dict(resolutions.get(payload.question_id) or {})
    new_text = payload.resolution_text.strip()
    # Changing wording resets client's approval so only exact shared wording is agreed_by_both.
    if prev.get("client_text") != new_text:
        prev["client_text"] = None
        prev["client_approved_at"] = None
    prev["freelancer_text"] = new_text
    prev["freelancer_approved_at"] = utcnow().isoformat()
    resolutions[payload.question_id] = prev
    session["resolutions"] = resolutions
    _save_session(db, owner_id=owner_id, project_id=project.id, session=session)
    return {"session": serialize_session_view(session, viewer="freelancer")}


# ---------- Public Client Share-Link Endpoints (No Account Required) ----------


@router.get("/align/{token}")
def client_get_alignment(token: str, db: Session = Depends(get_db)) -> Any:
    found = _find_session_by_token(db, token)
    if found is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "Alignment link not found.")
    _, _, session = found
    if is_expired(str(session.get("expires_at") or "")):
        return _error(status.HTTP_410_GONE, "link_expired", "This alignment link has expired.")
    return {"session": serialize_session_view(session, viewer="client")}


@router.post("/align/{token}/answers")
def client_submit_alignment_answers(
    token: str,
    payload: AlignmentAnswersSubmitIn,
    db: Session = Depends(get_db),
) -> Any:
    found = _find_session_by_token(db, token)
    if found is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "Alignment link not found.")
    owner_id, project_id, session = found
    if is_expired(str(session.get("expires_at") or "")):
        return _error(status.HTTP_410_GONE, "link_expired", "This alignment link has expired.")

    incoming, err = _validate_answer_submissions(session, payload.answers)
    if err is not None:
        return err
    assert incoming is not None

    valid_qids = {str(q["id"]) for q in session.get("questions") or []}
    c_answers = dict(session.get("client_answers") or {})

    # Once submitted, allow exact idempotent retries but block silent overwrites/replays.
    if session.get("client_submitted"):
        if _answers_match_existing(c_answers, incoming):
            return {"session": serialize_session_view(session, viewer="client")}
        return _error(
            status.HTTP_409_CONFLICT,
            "answers_locked",
            "Submitted client answers are locked and cannot be overwritten.",
        )

    now_iso = utcnow().isoformat()
    for qid, ans in incoming.items():
        c_answers[qid] = {**ans, "submitted_at": now_iso}
    session["client_answers"] = c_answers
    session["client_submitted"] = len(c_answers) >= len(valid_qids)
    _save_session(db, owner_id=owner_id, project_id=project_id, session=session)
    return {"session": serialize_session_view(session, viewer="client")}


@router.post("/align/{token}/approve")
def client_approve_resolution(
    token: str,
    payload: AlignmentResolutionIn,
    db: Session = Depends(get_db),
) -> Any:
    found = _find_session_by_token(db, token)
    if found is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "Alignment link not found.")
    owner_id, project_id, session = found
    if is_expired(str(session.get("expires_at") or "")):
        return _error(status.HTTP_410_GONE, "link_expired", "This alignment link has expired.")
    if not (session.get("freelancer_submitted") and session.get("client_submitted")):
        return _error(
            status.HTTP_409_CONFLICT,
            "answers_sealed",
            "Both sides must submit independent answers before approving a resolution.",
        )
    valid_qids = {str(q["id"]) for q in session.get("questions") or []}
    if payload.question_id not in valid_qids:
        return _error(
            status.HTTP_400_BAD_REQUEST,
            "invalid_question",
            f"Question '{payload.question_id}' does not belong to this alignment session.",
        )

    resolutions = dict(session.get("resolutions") or {})
    prev = dict(resolutions.get(payload.question_id) or {})
    prev["client_text"] = payload.resolution_text.strip()
    prev["client_approved_at"] = utcnow().isoformat()
    resolutions[payload.question_id] = prev
    session["resolutions"] = resolutions
    _save_session(db, owner_id=owner_id, project_id=project_id, session=session)
    return {"session": serialize_session_view(session, viewer="client")}
