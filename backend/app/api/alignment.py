from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AlignmentSessionRecord, Decision, RequestRecord, User
from app.security import get_current_user

router = APIRouter()


def fail(code, message, status_code=400):
    raise HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message, "details": {}},
    )


class CreateAlignment(BaseModel):
    expires_in_hours: int = Field(default=72, ge=1, le=168)
    question_ids: list[str] | None = None


class AnswerItem(BaseModel):
    question_id: str
    choice_key: str
    free_text: str = Field(default="", max_length=1000)


class SubmitAnswers(BaseModel):
    answers: list[AnswerItem] = Field(min_length=1, max_length=3)


class ResolveItem(BaseModel):
    question_id: str
    resolution_text: str = Field(min_length=2, max_length=1000)


DEFAULT_OPTIONS = [
    {"key": "included", "label": "Included in the agreed scope"},
    {"key": "excluded", "label": "Not included in this scope"},
    {"key": "later", "label": "Deferred to a later phase"},
    {"key": "something_else", "label": "Something else / needs discussion"},
]


def owned_request(db, request_id, user):
    req = db.scalar(
        select(RequestRecord).where(
            RequestRecord.id == request_id,
            RequestRecord.owner_id == user.id,
        )
    )
    if not req:
        fail("not_found", "Project request not found.", 404)
    return req


def build_question_pack(db, req):
    decisions = db.scalars(
        select(Decision)
        .where(
            Decision.request_id == req.id,
            Decision.review_state.notin_(["dismissed", "not_applicable"]),
        )
        .order_by(Decision.priority.desc(), Decision.created_at)
    ).all()

    questions = []
    for i, decision in enumerate(decisions):
        options = [
            {"key": str(o["key"]), "label": str(o.get("label", o["key"]))}
            for o in (decision.options or [])
            if o.get("key")
        ]
        questions.append({
            "id": decision.id,
            "code": decision.code,
            "group": "must_answer" if decision.review_state == "open" else "conflict",
            "category": "general",
            "category_label": "Scope & Content",
            "gate_key": None,
            "question": decision.question,
            "why_it_matters": decision.why_it_matters or "This decision affects the project scope.",
            "options": options or DEFAULT_OPTIONS,
            "version": 1,
            "wave": 1 if i < 3 else 2,
        })

    if not questions:
        questions = [{
            "id": "scope-confirmation",
            "code": "S-01",
            "group": "must_answer",
            "category": "general",
            "category_label": "Scope & Content",
            "gate_key": None,
            "question": "Does the current project description accurately represent the work you expect to receive?",
            "why_it_matters": "Confirm the overall expectations before work proceeds.",
            "options": DEFAULT_OPTIONS,
            "version": 1,
            "wave": 1,
        }]

    return {
        "questions": questions,
        "sections": [{"key": "general", "label": "Scope & Content", "count": len(questions)}],
        "gates": [],
        "counts": {
            "total": len(questions),
            "must_answer": sum(q["group"] == "must_answer" for q in questions),
            "conflict": sum(q["group"] == "conflict" for q in questions),
            "can_confirm_later": 0,
            "waves": max(q["wave"] for q in questions),
        },
        "wave_size": 3,
    }


def is_expired(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value <= datetime.now(timezone.utc)


def get_token_session(db, token):
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    row = db.scalar(
        select(AlignmentSessionRecord).where(
            AlignmentSessionRecord.token_hash == token_hash
        )
    )
    if not row or is_expired(row.expires_at):
        fail("alignment_unavailable", "This alignment link is unavailable or expired.", 404)

    req = db.get(RequestRecord, row.request_id)
    if not req:
        fail("not_found", "Project request not found.", 404)
    return row, req


def refresh_states(row):
    if not (row.freelancer_submitted_at and row.client_submitted_at):
        return

    questions = [dict(q) for q in row.questions]
    for q in questions:
        a = q.get("freelancer_answer") or {}
        b = q.get("client_answer") or {}

        if (
            a.get("choice_key") == "something_else"
            or b.get("choice_key") == "something_else"
            or a.get("free_text")
            or b.get("free_text")
        ):
            q["state"] = "needs_review"
        elif a.get("choice_key") == b.get("choice_key"):
            q["state"] = "match"
        else:
            q["state"] = "conflict"

    row.questions = questions


def submit_answers(row, answers, side):
    if is_expired(row.expires_at):
        fail("expired", "This alignment session has expired.", 410)

    stamp = f"{side}_submitted_at"
    answer_field = f"{side}_answer"

    if getattr(row, stamp):
        fail("already_submitted", "Answers have already been submitted.", 409)

    questions = [dict(q) for q in row.questions]
    supplied = {a.question_id: a for a in answers}

    if len(supplied) != len(questions) or set(supplied) != {q["id"] for q in questions}:
        fail("incomplete_answers", "Submit exactly one answer for every question.", 422)

    now = datetime.now(timezone.utc).isoformat()

    for q in questions:
        answer = supplied[q["id"]]
        valid_keys = {o["key"] for o in q["options"]}

        if answer.choice_key not in valid_keys:
            fail("invalid_option", "Selected option does not belong to this question.", 422)

        q[answer_field] = {
            "choice_key": answer.choice_key,
            "free_text": answer.free_text.strip(),
            "submitted_at": now,
        }

    row.questions = questions
    setattr(row, stamp, datetime.now(timezone.utc))


def serialize_session(row, req, share_path=None, viewer='owner'):
    both = bool(row.freelancer_submitted_at and row.client_submitted_at)
    expired = row.expires_at <= datetime.now(timezone.utc)

    questions = []
    for raw in row.questions:
        q = dict(raw)
        if not both:
            if viewer == "owner":
                q["client_answer"] = None
                q["state"] = "pending"
            else:
                q["freelancer_answer"] = None
                q["state"] = "pending"
        questions.append(q)

    states = [q["state"] for q in questions]
    return {
        "session_id": row.id,
        "project_title": req.title,
        "client_name": req.client_name,
        "status": "expired" if expired else ("revealed" if both else "sealed"),
        "expired": expired,
        "expires_at": row.expires_at.isoformat(),
        "created_at": row.created_at.isoformat(),
        "freelancer_submitted": bool(row.freelancer_submitted_at),
        "client_submitted": bool(row.client_submitted_at),
        "both_submitted": both,
        "provenance_notice": "Answers are independently submitted and stored. A match means identical selected options, not proof of shared understanding.",
        "match_disclaimer": "Free-text answers and other selections require human review.",
        "share_path": share_path,
        "share_link_active": not expired,
        "counts": {
            key: states.count(key)
            for key in ("pending", "match", "conflict", "needs_review", "agreed_by_both")
        },
        "questions": questions,
    }


@router.get("/requests/{request_id}/alignment/question-pack")
def get_question_pack(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = owned_request(db, request_id, user)
    return build_question_pack(db, req)


@router.get("/requests/{request_id}/alignment")
def get_alignment(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = owned_request(db, request_id, user)
    row = db.scalar(
        select(AlignmentSessionRecord)
        .where(AlignmentSessionRecord.request_id == req.id)
        .order_by(AlignmentSessionRecord.created_at.desc())
    )
    return {"session": serialize_session(row, req) if row else None}


@router.post("/requests/{request_id}/alignment", status_code=201)
def create_alignment(
    request_id: str,
    payload: CreateAlignment,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = owned_request(db, request_id, user)
    pack = build_question_pack(db, req)["questions"]

    if payload.question_ids:
        selected = set(payload.question_ids[:3])
        pack = [q for q in pack if q["id"] in selected]

    pack = pack[:3]
    if not pack:
        fail("no_questions", "No questions are available for this session.", 409)

    questions = [{
        "id": q["id"],
        "code": q["code"],
        "question": q["question"],
        "version": q["version"],
        "options": q["options"],
        "state": "pending",
        "explanation": q["why_it_matters"],
        "freelancer_answer": None,
        "client_answer": None,
        "resolution": {
            "freelancer_text": None,
            "freelancer_approved_at": None,
            "client_text": None,
            "client_approved_at": None,
        },
    } for q in pack]

    token = secrets.token_urlsafe(32)
    row = AlignmentSessionRecord(
        request_id=req.id,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        questions=questions,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours),
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    return {"session": serialize_session(row, req, f"/align/{token}")}


@router.post("/requests/{request_id}/alignment/freelancer-answers")
def submit_freelancer_answers(
    request_id: str,
    payload: SubmitAnswers,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = owned_request(db, request_id, user)
    row = db.scalar(
        select(AlignmentSessionRecord)
        .where(AlignmentSessionRecord.request_id == req.id)
        .order_by(AlignmentSessionRecord.created_at.desc())
    )
    if not row:
        fail("not_found", "Alignment session not found.", 404)

    submit_answers(row, payload.answers, "freelancer")
    refresh_states(row)
    db.commit()
    db.refresh(row)
    return {"session": serialize_session(row, req)}


@router.post("/requests/{request_id}/alignment/resolve")
def resolve_alignment(
    request_id: str,
    payload: ResolveItem,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = owned_request(db, request_id, user)
    row = db.scalar(
        select(AlignmentSessionRecord)
        .where(AlignmentSessionRecord.request_id == req.id)
        .order_by(AlignmentSessionRecord.created_at.desc())
    )
    if not row:
        fail("not_found", "Alignment session not found.", 404)

    if not (row.freelancer_submitted_at and row.client_submitted_at):
        fail("not_revealed", "Both parties must submit before resolving a mismatch.", 409)

    questions = [dict(q) for q in row.questions]
    q = next((item for item in questions if item["id"] == payload.question_id), None)
    if not q:
        fail("not_found", "Alignment question not found.", 404)

    if q.get("state") not in ("conflict", "needs_review"):
        fail("not_a_mismatch", "Only mismatched questions can be resolved.", 409)

    resolution = dict(q.get("resolution") or {})
    resolution.update({
        "freelancer_text": payload.resolution_text.strip(),
        "freelancer_approved_at": datetime.now(timezone.utc).isoformat(),
        "client_text": None,
        "client_approved_at": None,
    })
    q["resolution"] = resolution
    row.questions = questions

    db.commit()
    db.refresh(row)
    return {"session": serialize_session(row, req)}


@router.get("/align/{token}")
def client_get_alignment(token: str, db: Session = Depends(get_db)):
    row, req = get_token_session(db, token)
    return {"session": serialize_session(row, req, viewer="client")}


@router.post("/align/{token}/answers")
def client_submit_alignment(
    token: str,
    payload: SubmitAnswers,
    db: Session = Depends(get_db),
):
    row, req = get_token_session(db, token)
    submit_answers(row, payload.answers, "client")
    refresh_states(row)
    db.commit()
    db.refresh(row)
    return {"session": serialize_session(row, req, viewer="client")}


@router.post("/align/{token}/approve")
def client_approve_resolution(
    token: str,
    payload: ResolveItem,
    db: Session = Depends(get_db),
):
    row, req = get_token_session(db, token)

    if not (row.freelancer_submitted_at and row.client_submitted_at):
        fail("not_revealed", "Both parties must submit before approving a resolution.", 409)

    questions = [dict(q) for q in row.questions]
    q = next((item for item in questions if item["id"] == payload.question_id), None)
    if not q:
        fail("not_found", "Alignment question not found.", 404)

    resolution = dict(q.get("resolution") or {})
    proposal = resolution.get("freelancer_text")

    if not proposal or proposal != payload.resolution_text.strip():
        fail("resolution_mismatch", "Approval must match the proposed wording exactly.", 409)

    resolution.update({
        "client_text": payload.resolution_text.strip(),
        "client_approved_at": datetime.now(timezone.utc).isoformat(),
    })
    q["resolution"] = resolution
    q["state"] = "agreed_by_both"
    row.questions = questions

    db.commit()
    db.refresh(row)
    return {"session": serialize_session(row, req)}
