"""Immutable numbered approval baselines and baseline diff service."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import NotFoundError
from app.models.entities import Project
from app.models.scope import ScopeBaseline
from app.services import audit as audit_service
from app.services import brief as brief_service
from app.services import projects as projects_service


def approve_baseline(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    change_summary: str | None = None,
    snapshot: dict[str, Any] | None = None,
    commit: bool = True,
) -> ScopeBaseline:
    """Create a new immutable, numbered baseline from the current brief draft."""
    project = projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    draft = brief_service.get_brief_draft(db, owner_id=owner_id, project_id=project_id)

    db.execute(select(Project.id).where(Project.id == project_id).with_for_update()).scalar_one()
    current_max = db.execute(
        select(func.max(ScopeBaseline.baseline_number)).where(
            ScopeBaseline.project_id == project_id
        )
    ).scalar_one()
    next_number = 1 if current_max is None else int(current_max) + 1

    if snapshot is None:
        snapshot = {
            "sections": draft.sections_json,
            "deliverables": draft.deliverables_json,
            "acceptance_criteria": draft.acceptance_criteria_json,
        }
    baseline = ScopeBaseline(
        owner_id=owner_id,
        project_id=project_id,
        baseline_number=next_number,
        source_draft_version=draft.version,
        snapshot_json=snapshot,
        markdown=brief_service.render_brief_markdown(
            project_title=project.title,
            sections=snapshot.get("sections", []),
            deliverables=snapshot.get("deliverables", []),
            acceptance_criteria=snapshot.get("acceptance_criteria", []),
        ),
        change_summary=(change_summary or "").strip() or None,
        approved_by=owner_id,
    )
    db.add(baseline)
    db.flush()
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="scope_baseline",
        entity_id=baseline.id,
        action="approved",
        metadata={
            "baseline_number": next_number,
            "source_draft_version": draft.version,
        },
    )
    if commit:
        db.commit()
        db.refresh(baseline)
    return baseline


def list_baselines(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> list[ScopeBaseline]:
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    return list(
        db.execute(
            select(ScopeBaseline)
            .where(ScopeBaseline.owner_id == owner_id, ScopeBaseline.project_id == project_id)
            .order_by(ScopeBaseline.baseline_number.desc())
        )
        .scalars()
        .all()
    )


def get_baseline(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    baseline_id: uuid.UUID,
) -> ScopeBaseline:
    baseline = db.execute(
        select(ScopeBaseline).where(
            ScopeBaseline.id == baseline_id,
            ScopeBaseline.project_id == project_id,
            ScopeBaseline.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if baseline is None:
        raise NotFoundError("Scope baseline")
    return baseline


def get_latest_baseline(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> ScopeBaseline | None:
    return db.execute(
        select(ScopeBaseline)
        .where(ScopeBaseline.owner_id == owner_id, ScopeBaseline.project_id == project_id)
        .order_by(ScopeBaseline.baseline_number.desc())
        .limit(1)
    ).scalar_one_or_none()


def _flatten_snapshot_items(snapshot: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for sec in snapshot.get("sections", []):
        heading = str(sec.get("heading", ""))
        for item in sec.get("items", []):
            lines.append(f"[{heading}] {item.get('text', '')}")
    for d in snapshot.get("deliverables", []):
        lines.append(f"[Deliverable] {d.get('text', '')}")
    for ac in snapshot.get("acceptance_criteria", []):
        lines.append(f"[Acceptance criteria] {ac.get('text', '')}")
    return lines


def diff_baselines(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    from_baseline_id: uuid.UUID,
    to_baseline_id: uuid.UUID,
) -> tuple[int, int, list[str], list[str], int]:
    base_a = get_baseline(
        db, owner_id=owner_id, project_id=project_id, baseline_id=from_baseline_id
    )
    base_b = get_baseline(db, owner_id=owner_id, project_id=project_id, baseline_id=to_baseline_id)
    set_a = set(_flatten_snapshot_items(base_a.snapshot_json))
    set_b = set(_flatten_snapshot_items(base_b.snapshot_json))
    added = sorted(set_b - set_a)
    removed = sorted(set_a - set_b)
    unchanged_count = len(set_a & set_b)
    return base_a.baseline_number, base_b.baseline_number, added, removed, unchanged_count
