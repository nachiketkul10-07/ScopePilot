"""Expectation Match API routes (authenticated freelancer + public expiring client link).

Zero destructive DB migrations: persists session snapshots cleanly in `audit_events`
with `entity_type = "expectation_match_session"`.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_workspace
from app.api.v1.frontend_adapter import (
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


def _find_session_by_token(
    db: Session,
    raw_token: str,
) -> tuple[uuid.UUID, uuid.UUID, dict[str, Any]] | None:
    target_hash = hash_token(raw_token)
    rows = db.execute(
        select(AuditEvent)
        .where(
            AuditEvent.entity_type == ENTITY_TYPE,
            AuditEvent.action == ACTION_STATE,
        )
        .order_by(AuditEvent.created_at.desc())
    ).scalars().all()
    seen_projects: set[uuid.UUID] = set()
    for row in rows:
        if row.project_id is None or row.project_id in seen_projects:
            continue
        seen_projects.add(row.project_id)
        meta = row.metadata_json or {}
        if isinstance(meta, dict) and meta.get("token_hash") == target_hash:
            return row.owner_id, row.project_id, dict(meta)
    return None


def _save_session(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    session: dict[str, Any],
) -> None:
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type=ENTITY_TYPE,
        entity_id=uuid.UUID(session["session_id"]),
        action=ACTION_STATE,
        metadata=session,
    )
    db.commit()


# ---------- Authenticated Freelancer Endpoints ----------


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
        "raw_token": raw_token,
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
    return {"session": serialize_session_view(session, viewer="freelancer")}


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

    session = _latest_session_for_project(db, owner_id=owner_id, project_id=project.id)
    if session is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "No active alignment session.")
    if is_expired(str(session.get("expires_at") or "")):
        return _error(status.HTTP_410_GONE, "link_expired", "Alignment session has expired.")

    valid_qids = {str(q["id"]) for q in session.get("questions") or []}
    f_answers = dict(session.get("freelancer_answers") or {})
    for item in payload.answers:
        if item.question_id not in valid_qids:
            continue
        f_answers[item.question_id] = {
            "choice_key": item.choice_key.strip(),
            "free_text": item.free_text.strip(),
            "submitted_at": utcnow().isoformat(),
        }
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

    session = _latest_session_for_project(db, owner_id=owner_id, project_id=project.id)
    if session is None:
        return _error(status.HTTP_404_NOT_FOUND, "not_found", "No active alignment session.")
    if not (session.get("freelancer_submitted") and session.get("client_submitted")):
        return _error(
            status.HTTP_409_CONFLICT,
            "answers_sealed",
            "Both sides must submit independent answers before resolving mismatches.",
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

    valid_qids = {str(q["id"]) for q in session.get("questions") or []}
    c_answers = dict(session.get("client_answers") or {})
    for item in payload.answers:
        if item.question_id not in valid_qids:
            continue
        c_answers[item.question_id] = {
            "choice_key": item.choice_key.strip(),
            "free_text": item.free_text.strip(),
            "submitted_at": utcnow().isoformat(),
        }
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

    resolutions = dict(session.get("resolutions") or {})
    prev = dict(resolutions.get(payload.question_id) or {})
    prev["client_text"] = payload.resolution_text.strip()
    prev["client_approved_at"] = utcnow().isoformat()
    resolutions[payload.question_id] = prev
    session["resolutions"] = resolutions
    _save_session(db, owner_id=owner_id, project_id=project_id, session=session)
    return {"session": serialize_session_view(session, viewer="client")}
