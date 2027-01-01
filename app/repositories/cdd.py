"""Owner-scoped repository for CDD decisions and trigger quotations."""

from __future__ import annotations

import uuid

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.cdd import Decision, DecisionTrigger
from app.models.pipeline import Finding, FindingQuote


def decision_ids_using_rejected_evidence(
    db: Session, *, owner_id: uuid.UUID, project_id: uuid.UUID,
    rejected_finding_ids: set[uuid.UUID] | None = None,
) -> set[uuid.UUID]:
    """Find AI decisions whose triggers overlap a rejected finding in the same message."""
    rejected = rejected_finding_ids
    if rejected is None:
        rejected = set(db.scalars(select(Finding.id).where(
            Finding.owner_id == owner_id, Finding.project_id == project_id,
            Finding.review_status == "rejected",
        )))
    if not rejected:
        return set()
    ids = rejected_trigger_ids(db, owner_id=owner_id, project_ids=[project_id])
    if rejected:
        ids.update(db.scalars(select(Decision.id).where(
            Decision.owner_id == owner_id, Decision.project_id == project_id,
            or_(*(condition for finding_id in rejected for condition in (
                Decision.dedup_key == f"gap:{finding_id}",
                Decision.dedup_key.startswith(f"gap:{finding_id}:"),
            ))),
        )))
    return ids


def rejected_trigger_ids(
    db: Session, *, owner_id: uuid.UUID, project_ids: list[uuid.UUID],
) -> set[uuid.UUID]:
    return set(db.scalars(
        select(Decision.id)
        .join(DecisionTrigger, DecisionTrigger.decision_id == Decision.id)
        .join(
            FindingQuote,
            and_(
                FindingQuote.request_id == DecisionTrigger.request_id,
                FindingQuote.start_offset < DecisionTrigger.end_offset,
                DecisionTrigger.start_offset < FindingQuote.end_offset,
            ),
        )
        .join(Finding, Finding.id == FindingQuote.finding_id)
        .where(
            Decision.owner_id == owner_id,
            Decision.project_id.in_(project_ids),
            Decision.basis == "ai_suggested",
            Finding.owner_id == owner_id,
            Finding.project_id.in_(project_ids),
            Finding.review_status == "rejected",
        )
        .distinct()
    ))


def get_decision_by_dedup_key(
    db: Session,
    *,
    request_id: uuid.UUID,
    dedup_key: str,
) -> Decision | None:
    stmt = (
        select(Decision)
        .options(selectinload(Decision.triggers))
        .where(Decision.request_id == request_id, Decision.dedup_key == dedup_key)
    )
    return db.execute(stmt).scalar_one_or_none()


def get_decision_for_owner(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    decision_id: uuid.UUID,
) -> Decision | None:
    stmt = (
        select(Decision)
        .options(selectinload(Decision.triggers))
        .where(
            Decision.id == decision_id,
            Decision.project_id == project_id,
            Decision.owner_id == owner_id,
        )
    )
    return db.execute(stmt).scalar_one_or_none()


def list_decisions_for_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID | None = None,
    include_removed: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[Decision], int]:
    filters = [Decision.owner_id == owner_id, Decision.project_id == project_id]
    if request_id is not None:
        filters.append(Decision.request_id == request_id)
    if not include_removed:
        filters.append(Decision.validation_status == "accepted")

    total = int(db.execute(select(func.count(Decision.id)).where(*filters)).scalar_one())
    items_stmt = (
        select(Decision)
        .options(selectinload(Decision.triggers))
        .where(*filters)
        .order_by(Decision.blocking.desc(), Decision.priority.asc(), Decision.created_at.asc())
        .limit(limit)
        .offset(offset)
    )
    items = list(db.execute(items_stmt).scalars().all())
    return items, total


def create_decision_with_triggers(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID,
    job_id: uuid.UUID | None,
    decision_text: str,
    options: list[str],
    why_it_matters: str,
    affects: list[str],
    blocking: bool,
    basis: str,
    domain_rule_id: str | None,
    priority: str,
    validation_status: str,
    rejection_reason: str | None,
    dedup_key: str,
    triggers: list[tuple[str, int, int]],
    review_status: str = "pending",
    flush: bool = True,
) -> Decision:
    decision = Decision(
        owner_id=owner_id,
        project_id=project_id,
        request_id=request_id,
        job_id=job_id,
        decision_text=decision_text.strip(),
        original_text=decision_text.strip(),
        options_json=options,
        why_it_matters=why_it_matters.strip(),
        affected_labels_json=affects,
        blocking=blocking,
        basis=basis,
        domain_rule_id=domain_rule_id,
        priority=priority,
        status="open",
        validation_status=validation_status,
        rejection_reason=rejection_reason,
        review_status=review_status,
        dedup_key=dedup_key,
    )
    decision.triggers = [
        DecisionTrigger(request_id=request_id, quote_text=quote_text,
                        start_offset=start, end_offset=end)
        for quote_text, start, end in triggers
    ]
    db.add(decision)
    if flush:
        db.flush()
    return decision
