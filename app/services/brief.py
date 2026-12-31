"""Deterministic brief, deliverables, and acceptance-criteria composition service.

Product rule (§2.4 & §8):
- Only human-reviewed Confirmed findings and human-confirmed decision answers may appear
  as definite statements.
- Everything unresolved explicitly reads "To be confirmed".
- Composed in code (no LLM call can add scope). Manual edits are labelled `user_added`.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ConflictError, NotFoundError, ValidationAppError
from app.models.cdd import Decision
from app.models.pipeline import Finding
from app.models.scope import BriefDraft
from app.services import audit as audit_service
from app.services import projects as projects_service


def render_brief_markdown(
    *,
    project_title: str,
    sections: list[dict[str, Any]],
    deliverables: list[dict[str, Any]],
    acceptance_criteria: list[dict[str, Any]],
) -> str:
    lines = [f"# Project Brief: {project_title}", ""]
    for sec in sections:
        heading = str(sec.get("heading", "Scope"))
        lines.append(f"## {heading}")
        lines.append("")
        items = sec.get("items", [])
        if not items:
            lines.append("- To be confirmed")
        else:
            for item in items:
                text = str(item.get("text", "")).strip()
                source = str(item.get("source", ""))
                suffix = " [user-added]" if source == "user_added" else ""
                lines.append(f"- {text}{suffix}")
        lines.append("")

    lines.append("## Deliverables checklist")
    lines.append("")
    if not deliverables:
        lines.append("- [ ] To be confirmed")
    else:
        for d in deliverables:
            text = str(d.get("text", "")).strip()
            source = str(d.get("source", ""))
            suffix = " [user-added]" if source == "user_added" else ""
            lines.append(f"- [ ] {text}{suffix}")
    lines.append("")

    lines.append("## Acceptance criteria")
    lines.append("")
    if not acceptance_criteria:
        lines.append("- To be confirmed")
    else:
        for ac in acceptance_criteria:
            text = str(ac.get("text", "")).strip()
            source = str(ac.get("source", ""))
            suffix = " [user-added]" if source == "user_added" else ""
            lines.append(f"- {text}{suffix}")
    return "\n".join(lines).strip() + "\n"


def generate_brief_draft(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> BriefDraft:
    """Compose brief draft deterministically from reviewed findings & confirmed decisions."""
    project = projects_service.get_project(db, owner_id=owner_id, project_id=project_id)

    reviewed_findings = list(
        db.execute(
            select(Finding)
            .where(
                Finding.owner_id == owner_id,
                Finding.project_id == project_id,
                Finding.validation_status == "accepted",
                Finding.review_status.in_(("confirmed", "edited", "reclassified")),
            )
            .order_by(Finding.created_at.asc())
        )
        .scalars()
        .all()
    )
    accepted_decisions = list(
        db.execute(
            select(Decision)
            .where(
                Decision.owner_id == owner_id,
                Decision.project_id == project_id,
                Decision.validation_status == "accepted",
                Decision.review_status.in_(("accepted", "edited")),
            )
            .order_by(Decision.blocking.desc(), Decision.created_at.asc())
        )
        .scalars()
        .all()
    )

    confirmed_scope: list[dict[str, Any]] = []
    tbc_items: list[dict[str, Any]] = []
    deliverables: list[dict[str, Any]] = []
    acceptance_criteria: list[dict[str, Any]] = []

    for f in reviewed_findings:
        if f.certainty == "confirmed":
            entry = {
                "text": f.statement,
                "source": "user_added" if f.is_user_added else "finding",
                "finding_id": str(f.id),
                "kind": f.kind,
            }
            if f.kind == "deliverable":
                deliverables.append(entry)
            elif f.kind == "acceptance_criteria":
                acceptance_criteria.append(entry)
            else:
                confirmed_scope.append(entry)
        else:
            tbc_items.append(
                {
                    "text": f"To be confirmed — {f.statement}",
                    "source": "tbc",
                    "finding_id": str(f.id),
                    "kind": f.kind,
                }
            )

    confirmed_decisions: list[dict[str, Any]] = []
    for dec in accepted_decisions:
        if dec.status == "resolved" and dec.selected_answer:
            confirmed_decisions.append(
                {
                    "text": f"{dec.decision_text} — Agreed: {dec.selected_answer}",
                    "source": "decision",
                    "decision_id": str(dec.id),
                }
            )
        else:
            tbc_items.append(
                {
                    "text": f"To be confirmed — {dec.decision_text}",
                    "source": "tbc",
                    "decision_id": str(dec.id),
                }
            )

    # Preserve existing manual user_added additions across regeneration.
    existing = db.execute(
        select(BriefDraft).where(
            BriefDraft.project_id == project_id,
            BriefDraft.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        for sec in existing.sections_json:
            for item in sec.get("items", []):
                if item.get("source") == "user_added":
                    confirmed_scope.append(item)
        for d in existing.deliverables_json:
            if d.get("source") == "user_added":
                deliverables.append(d)
        for ac in existing.acceptance_criteria_json:
            if ac.get("source") == "user_added":
                acceptance_criteria.append(ac)

    sections: list[dict[str, Any]] = [
        {"heading": "Confirmed scope", "items": confirmed_scope},
        {"heading": "Agreed decisions", "items": confirmed_decisions},
        {"heading": "Open items (To be confirmed)", "items": tbc_items},
    ]
    markdown = render_brief_markdown(
        project_title=project.title,
        sections=sections,
        deliverables=deliverables,
        acceptance_criteria=acceptance_criteria,
    )

    if existing is None:
        draft = BriefDraft(
            owner_id=owner_id,
            project_id=project_id,
            sections_json=sections,
            deliverables_json=deliverables,
            acceptance_criteria_json=acceptance_criteria,
            markdown_cache=markdown,
            version=1,
        )
        db.add(draft)
    else:
        existing.sections_json = sections
        existing.deliverables_json = deliverables
        existing.acceptance_criteria_json = acceptance_criteria
        existing.markdown_cache = markdown
        existing.version += 1
        draft = existing

    db.flush()
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="brief_draft",
        entity_id=draft.id,
        action="generated",
        metadata={"version": draft.version},
    )
    db.commit()
    db.refresh(draft)
    return draft


def get_brief_draft(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> BriefDraft:
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    draft = db.execute(
        select(BriefDraft).where(
            BriefDraft.project_id == project_id,
            BriefDraft.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if draft is None:
        raise NotFoundError("Brief draft")
    return draft


def add_manual_brief_item(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    target: str,
    text: str,
    expected_version: int,
    section_heading: str = "Confirmed scope",
) -> BriefDraft:
    """Append a user-added item to the draft (labelled source='user_added')."""
    project = projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    draft = get_brief_draft(db, owner_id=owner_id, project_id=project_id)
    if draft.version != expected_version:
        raise ConflictError(
            "This brief was modified elsewhere. Refresh and try again.",
            code="version_conflict",
        )
    cleaned = text.strip()
    if not cleaned:
        raise ValidationAppError("Item text cannot be empty.")

    entry = {"text": cleaned, "source": "user_added"}
    sections = [dict(s, items=list(s.get("items", []))) for s in draft.sections_json]
    deliverables = list(draft.deliverables_json)
    acceptance = list(draft.acceptance_criteria_json)

    if target == "deliverable":
        deliverables.append(entry)
    elif target == "acceptance_criteria":
        acceptance.append(entry)
    elif target == "section":
        matched = next(
            (s for s in sections if str(s.get("heading", "")).lower() == section_heading.lower()),
            None,
        )
        if matched is None:
            sections.append({"heading": section_heading, "items": [entry]})
        else:
            matched["items"].append(entry)
    else:
        raise ValidationAppError(f"Unsupported brief target: {target}.")

    draft.sections_json = sections
    draft.deliverables_json = deliverables
    draft.acceptance_criteria_json = acceptance
    draft.markdown_cache = render_brief_markdown(
        project_title=project.title,
        sections=sections,
        deliverables=deliverables,
        acceptance_criteria=acceptance,
    )
    draft.version += 1
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="brief_draft",
        entity_id=draft.id,
        action="manual_item_added",
        metadata={"target": target, "version": draft.version},
    )
    db.commit()
    db.refresh(draft)
    return draft
