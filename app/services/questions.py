"""Neutral client question generator built from accepted decisions and open gaps."""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ConflictError, NotFoundError, ValidationAppError
from app.models.cdd import Decision
from app.models.pipeline import Finding
from app.models.scope import Question
from app.services import audit as audit_service
from app.services import projects as projects_service

UNIVERSAL_OPTIONS = ("Not sure", "Something else")


def _with_universal_options(options: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for opt in [*options, *UNIVERSAL_OPTIONS]:
        cleaned = opt.strip()
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            result.append(cleaned)
    return result


def _gap_to_neutral_question(statement: str) -> str:
    cleaned = statement.strip().rstrip(".")
    if cleaned.endswith("?"):
        return cleaned
    return f"Could you clarify: {cleaned}?"


def generate_questions(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> list[Question]:
    """Generate/sync neutral questions from accepted decisions and reviewed missing_info gaps."""
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)

    # ONLY human-accepted/edited decisions reach client questions.
    accepted_decisions = list(
        db.execute(
            select(Decision)
            .where(
                Decision.owner_id == owner_id,
                Decision.project_id == project_id,
                Decision.validation_status == "accepted",
                Decision.review_status.in_(("accepted", "edited")),
            )
            .order_by(Decision.blocking.desc(), Decision.priority.asc(), Decision.created_at.asc())
        )
        .scalars()
        .all()
    )
    open_gaps = list(
        db.execute(
            select(Finding)
            .where(
                Finding.owner_id == owner_id,
                Finding.project_id == project_id,
                Finding.validation_status == "accepted",
                Finding.review_status.in_(("confirmed", "edited", "reclassified")),
                Finding.certainty == "missing",
            )
            .order_by(Finding.created_at.asc())
        )
        .scalars()
        .all()
    )

    existing_by_key = {
        q.dedup_key: q
        for q in db.execute(
            select(Question).where(
                Question.owner_id == owner_id,
                Question.project_id == project_id,
            )
        )
        .scalars()
        .all()
    }

    ordered_keys: list[str] = []
    for rank_idx, dec in enumerate(accepted_decisions, start=1):
        dedup_key = hashlib.sha256(f"decision::{dec.id}".encode()).hexdigest()
        ordered_keys.append(dedup_key)
        options = _with_universal_options(list(dec.options_json))
        if dedup_key in existing_by_key:
            q = existing_by_key[dedup_key]
            q.prompt_text = dec.decision_text
            q.options_json = options
            q.rank = rank_idx
            q.is_top_three = rank_idx <= 3
        else:
            db.add(
                Question(
                    owner_id=owner_id,
                    project_id=project_id,
                    decision_id=dec.id,
                    gap_finding_id=None,
                    dedup_key=dedup_key,
                    prompt_text=dec.decision_text,
                    options_json=options,
                    rank=rank_idx,
                    is_top_three=rank_idx <= 3,
                )
            )

    offset = len(accepted_decisions)
    for gap_idx, gap in enumerate(open_gaps, start=1):
        rank_val = offset + gap_idx
        dedup_key = hashlib.sha256(f"gap::{gap.id}".encode()).hexdigest()
        ordered_keys.append(dedup_key)
        prompt_text = _gap_to_neutral_question(gap.statement)
        options = _with_universal_options([])
        if dedup_key in existing_by_key:
            q = existing_by_key[dedup_key]
            q.prompt_text = prompt_text
            q.options_json = options
            q.rank = rank_val
            q.is_top_three = rank_val <= 3
        else:
            db.add(
                Question(
                    owner_id=owner_id,
                    project_id=project_id,
                    decision_id=None,
                    gap_finding_id=gap.id,
                    dedup_key=dedup_key,
                    prompt_text=prompt_text,
                    options_json=options,
                    rank=rank_val,
                    is_top_three=rank_val <= 3,
                )
            )

    db.flush()
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="question",
        action="generated",
        metadata={"count": len(ordered_keys)},
    )
    db.commit()
    return list_questions(db, owner_id=owner_id, project_id=project_id)


def list_questions(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> list[Question]:
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    return list(
        db.execute(
            select(Question)
            .where(Question.owner_id == owner_id, Question.project_id == project_id)
            .order_by(Question.rank.asc(), Question.created_at.asc())
        )
        .scalars()
        .all()
    )


def answer_question(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    question_id: uuid.UUID,
    selected_answer: str,
    answer_detail: str | None,
    confirmed_by_human: bool,
    expected_version: int,
) -> Question:
    q = db.execute(
        select(Question).where(
            Question.id == question_id,
            Question.project_id == project_id,
            Question.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if q is None:
        raise NotFoundError("Question")
    if q.version != expected_version:
        raise ConflictError(
            "This question was updated elsewhere. Refresh and try again.",
            code="version_conflict",
        )
    cleaned_answer = selected_answer.strip()
    if not cleaned_answer:
        raise ValidationAppError("Answer cannot be empty.")

    q.selected_answer = cleaned_answer
    q.answer_detail = (answer_detail or "").strip() or None
    q.confirmed_by_human = confirmed_by_human
    q.version += 1

    # Sync confirmed answer back to linked decision (only if human confirmed and not "Not sure").
    if confirmed_by_human and q.decision_id is not None and cleaned_answer.lower() != "not sure":
        dec = db.get(Decision, q.decision_id)
        if dec is not None and dec.owner_id == owner_id:
            dec.selected_answer = (
                f"{cleaned_answer} ({q.answer_detail})"
                if q.answer_detail and cleaned_answer.lower() == "something else"
                else cleaned_answer
            )
            dec.answer_note = q.answer_detail
            dec.answer_source = "user_confirmed"
            dec.status = "resolved"
            dec.version += 1

    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="question",
        entity_id=q.id,
        action="answered",
        metadata={"confirmed_by_human": confirmed_by_human, "version": q.version},
    )
    db.commit()
    db.refresh(q)
    return q


def render_questions_markdown(project_title: str, questions: list[Question]) -> str:
    lines = [f"# Client Questions: {project_title}", ""]
    top = [q for q in questions if q.is_top_three]
    rest = [q for q in questions if not q.is_top_three]

    if top:
        lines.append("## Suggested first (up to 3)")
        lines.append("")
        for idx, q in enumerate(top, start=1):
            lines.append(f"{idx}. {q.prompt_text}")
            lines.append(f"   - Options: {' / '.join(q.options_json)}")
        lines.append("")

    if rest:
        lines.append("## Additional questions")
        lines.append("")
        for idx, q in enumerate(rest, start=len(top) + 1):
            lines.append(f"{idx}. {q.prompt_text}")
            lines.append(f"   - Options: {' / '.join(q.options_json)}")
        lines.append("")

    if not questions:
        lines.append("_No open questions at this time._")
    return "\n".join(lines).strip() + "\n"
