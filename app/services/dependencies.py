"""Work items, decision links, and deterministic Hold / Safe / Not-yet-reviewed computation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.errors import ConflictError, NotFoundError, ValidationAppError
from app.models.cdd import Decision
from app.models.pipeline import Finding
from app.models.scope import DecisionWorkItemLink, WorkItem
from app.repositories.cdd import decision_ids_using_rejected_evidence
from app.services import audit as audit_service
from app.services import projects as projects_service
from app.services.work_item_labels import work_item_key


@dataclass(frozen=True)
class ComputedLinkView:
    id: uuid.UUID
    decision_id: uuid.UUID
    decision_text: str
    decision_status: str
    link_basis: str
    review_status: str
    version: int


@dataclass(frozen=True)
class ComputedWorkItemView:
    id: uuid.UUID
    title: str
    description: str
    is_user_added: bool
    computed_status: str  # "on_hold" | "safe_to_start" | "not_yet_reviewed"
    explanation: str
    blocking_decisions: list[str]
    links: list[ComputedLinkView]
    version: int


def compute_work_item_status(
    *,
    links_with_decisions: list[tuple[DecisionWorkItemLink, Decision]],
) -> tuple[str, str, list[str]]:
    """Deterministically compute work-item readiness. Never treat missing info as safe.

    Rules:
    - On hold: at least one verified link points to an unresolved, non-dismissed decision.
    - Not yet reviewed: no usable links, or an unverified link still lacks an answer.
    - Safe to start: every verified blocker is cleared and every unverified link
      has a recorded answer. Readiness is provisional and does not verify the link.
    """
    active_links = [
        (link, dec) for link, dec in links_with_decisions if link.review_status != "rejected"
    ]
    if not active_links:
        return (
            "not_yet_reviewed",
            "Check what this work needs before starting.",
            [],
        )

    verified_unresolved: list[str] = []
    unverified_count = 0
    for link, dec in active_links:
        if link.review_status == "unverified":
            if dec.status != "resolved" or not (dec.selected_answer or "").strip():
                unverified_count += 1
        elif (
            link.review_status == "verified"
            and dec.status != "resolved"
            and dec.review_status not in {"dismissed", "not_applicable"}
        ):
            verified_unresolved.append(dec.decision_text)

    if verified_unresolved:
        joined = "; ".join(verified_unresolved)
        return (
            "on_hold",
            f"Ask the client before starting: {joined}",
            verified_unresolved,
        )

    if unverified_count > 0:
        return (
            "not_yet_reviewed",
            "Check the suggested connection with the client before committing to this part.",
            [],
        )

    return (
        "safe_to_start",
        "Ready for now. Revisit this work if an answer changes after client review.",
        [],
    )


def create_work_item(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    title: str,
    description: str = "",
    source_finding_id: uuid.UUID | None = None,
    is_user_added: bool = True,
) -> WorkItem:
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    cleaned_title = title.strip()
    if not cleaned_title:
        raise ValidationAppError("Work item title cannot be empty.")
    item = WorkItem(
        owner_id=owner_id,
        project_id=project_id,
        title=cleaned_title,
        description=description.strip(),
        source_finding_id=source_finding_id,
        is_user_added=is_user_added,
    )
    db.add(item)
    db.flush()
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="work_item",
        entity_id=item.id,
        action="created",
        metadata={"is_user_added": is_user_added},
    )
    db.commit()
    db.refresh(item)
    return item


def delete_work_item(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    work_item_id: uuid.UUID,
) -> None:
    item = db.execute(
        select(WorkItem).where(
            WorkItem.id == work_item_id,
            WorkItem.project_id == project_id,
            WorkItem.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if item is None:
        raise NotFoundError("Work item")
    db.delete(item)
    db.commit()


def create_link(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    decision_id: uuid.UUID,
    work_item_id: uuid.UUID,
    link_basis: str = "user_added",
) -> DecisionWorkItemLink:
    """Link a decision to a work item. AI/domain links start unverified until human review."""
    item = db.execute(
        select(WorkItem).where(
            WorkItem.id == work_item_id,
            WorkItem.project_id == project_id,
            WorkItem.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if item is None:
        raise NotFoundError("Work item")
    dec = db.execute(
        select(Decision).where(
            Decision.id == decision_id,
            Decision.project_id == project_id,
            Decision.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if dec is None:
        raise NotFoundError("Decision")

    existing = db.execute(
        select(DecisionWorkItemLink).where(
            DecisionWorkItemLink.decision_id == decision_id,
            DecisionWorkItemLink.work_item_id == work_item_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    # AI-suggested and domain-rule links are always unverified until a person checks them.
    initial_review = "verified" if link_basis == "user_added" else "unverified"
    link = DecisionWorkItemLink(
        owner_id=owner_id,
        project_id=project_id,
        decision_id=decision_id,
        work_item_id=work_item_id,
        link_basis=link_basis,
        review_status=initial_review,
    )
    db.add(link)
    db.flush()
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="decision_work_item_link",
        entity_id=link.id,
        action="created",
        metadata={"link_basis": link_basis, "review_status": initial_review},
    )
    db.commit()
    db.refresh(link)
    return link


def review_link(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    link_id: uuid.UUID,
    review_status: str,
    expected_version: int,
) -> DecisionWorkItemLink:
    link = db.execute(
        select(DecisionWorkItemLink).where(
            DecisionWorkItemLink.id == link_id,
            DecisionWorkItemLink.project_id == project_id,
            DecisionWorkItemLink.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if link is None:
        raise NotFoundError("Dependency link")
    if link.version != expected_version:
        raise ConflictError(
            "This link was updated elsewhere. Refresh and try again.",
            code="version_conflict",
        )
    if review_status not in {"verified", "rejected"}:
        raise ValidationAppError("Link review status must be 'verified' or 'rejected'.")

    link.review_status = review_status
    link.version += 1
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="decision_work_item_link",
        entity_id=link.id,
        action=f"reviewed_{review_status}",
        metadata={"version": link.version},
    )
    db.commit()
    db.refresh(link)
    return link


def list_work_items_with_status(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    excluded_decision_ids: set[uuid.UUID] | None = None,
    group_equivalent_titles: bool = False,
) -> list[ComputedWorkItemView]:
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    if excluded_decision_ids is None:
        excluded_decision_ids = decision_ids_using_rejected_evidence(
            db, owner_id=owner_id, project_id=project_id
        )
    items = load_work_items(db, owner_id=owner_id, project_id=project_id)
    decisions_map = {
        d.id: d
        for d in db.execute(
            select(Decision).where(
                Decision.owner_id == owner_id,
                Decision.project_id == project_id,
            )
        )
        .scalars()
        .all()
    }

    rejected_findings = set(db.scalars(select(Finding.id).where(
        Finding.owner_id == owner_id, Finding.project_id == project_id,
        Finding.review_status == "rejected",
    )))
    return compute_work_item_views(items, decisions_map, excluded_decision_ids, rejected_findings,
                                   group_equivalent_titles=group_equivalent_titles)


def load_work_items(db: Session, *, owner_id: uuid.UUID, project_id: uuid.UUID) -> list[WorkItem]:
    return list(db.execute(
        select(WorkItem).options(joinedload(WorkItem.links))
        .where(WorkItem.owner_id == owner_id, WorkItem.project_id == project_id)
        .order_by(WorkItem.created_at.asc())
        .execution_options(populate_existing=True)
    ).unique().scalars().all())


def compute_work_item_views(
    items: list[WorkItem], decisions_map: dict[uuid.UUID, Decision],
    excluded_decision_ids: set[uuid.UUID], rejected_findings: set[uuid.UUID], *,
    group_equivalent_titles: bool = False,
) -> list[ComputedWorkItemView]:
    """Compute the same readiness from already loaded, owner-scoped graph data."""
    groups: dict[str, list[WorkItem]] = {}
    for item in items:
        if item.source_finding_id in rejected_findings and not item.links:
            continue
        key = work_item_key(item.title) if group_equivalent_titles and not item.is_user_added else str(item.id)
        groups.setdefault(key, []).append(item)

    views: list[ComputedWorkItemView] = []
    for group in groups.values():
        item = group[0]
        # Keep the strongest recorded review when two aliases link the same decision.
        link_rank = {"unverified": 0, "rejected": 1, "verified": 2}
        links_by_decision: dict[uuid.UUID, DecisionWorkItemLink] = {}
        for member in group:
            for link in member.links:
                previous = links_by_decision.get(link.decision_id)
                if previous is None or link_rank[link.review_status] > link_rank[previous.review_status]:
                    links_by_decision[link.decision_id] = link
        pairs: list[tuple[DecisionWorkItemLink, Decision]] = []
        link_views: list[ComputedLinkView] = []
        has_excluded_links = False
        for link in links_by_decision.values():
            if link.decision_id in excluded_decision_ids:
                has_excluded_links = True
                continue
            dec = decisions_map.get(link.decision_id)
            if dec is None:
                continue
            pairs.append((link, dec))
            link_views.append(
                ComputedLinkView(
                    id=link.id,
                    decision_id=dec.id,
                    decision_text=dec.decision_text,
                    decision_status=dec.status,
                    link_basis=link.link_basis,
                    review_status=link.review_status,
                    version=link.version,
                )
            )
        description = item.description
        if (
            has_excluded_links and not item.is_user_added
            and description.startswith("Affected by decision: ")
        ):
            remaining = next(
                (dec.decision_text for link, dec in pairs if link.review_status != "rejected"),
                None,
            )
            if remaining is None:
                continue
            description = f"Affected by decision: {remaining}"
        status_code, explanation, blockers = compute_work_item_status(links_with_decisions=pairs)
        views.append(
            ComputedWorkItemView(
                id=item.id,
                title=item.title,
                description=description,
                is_user_added=item.is_user_added,
                computed_status=status_code,
                explanation=explanation,
                blocking_decisions=blockers,
                links=link_views,
                version=item.version,
            )
        )
    return views
