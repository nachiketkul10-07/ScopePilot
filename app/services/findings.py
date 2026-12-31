"""Human finding review and manual finding creation service."""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.errors import ConflictError, NotFoundError, ValidationAppError
from app.models.pipeline import Finding
from app.repositories import pipeline as pipeline_repo
from app.services import audit as audit_service
from app.services import projects as projects_service
from app.services import requests as requests_service
from app.services.quote_validator import validate_finding_quotes


def get_finding_for_owner(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    finding_id: uuid.UUID,
) -> Finding:
    stmt = (
        select(Finding)
        .options(selectinload(Finding.quotes))
        .where(
            Finding.id == finding_id,
            Finding.project_id == project_id,
            Finding.owner_id == owner_id,
        )
    )
    finding = db.execute(stmt).scalar_one_or_none()
    if finding is None:
        raise NotFoundError("Finding")
    return finding


def list_reviewed_findings_for_request(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID,
) -> list[Finding]:
    """Return human-reviewed, non-rejected findings eligible for CDD input."""
    stmt = (
        select(Finding)
        .options(selectinload(Finding.quotes))
        .where(
            Finding.owner_id == owner_id,
            Finding.project_id == project_id,
            Finding.request_id == request_id,
            Finding.validation_status == "accepted",
            Finding.review_status.in_(("confirmed", "edited", "reclassified")),
        )
        .order_by(Finding.created_at.asc())
    )
    return list(db.execute(stmt).scalars().all())


def review_finding(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    finding_id: uuid.UUID,
    action: str,
    expected_version: int,
    statement: str | None = None,
    kind: str | None = None,
    certainty: str | None = None,
) -> Finding:
    """Confirm, edit, reclassify, or reject a finding while keeping original quotes intact."""
    finding = get_finding_for_owner(
        db,
        owner_id=owner_id,
        project_id=project_id,
        finding_id=finding_id,
    )
    if finding.version != expected_version:
        raise ConflictError(
            "This finding was updated elsewhere. Refresh and try again.",
            code="version_conflict",
        )
    if finding.validation_status == "rejected":
        raise ValidationAppError("Validation-rejected findings cannot be confirmed for scope.")

    if action == "confirm":
        finding.review_status = "confirmed"
    elif action == "edit":
        cleaned = (statement or "").strip()
        if not cleaned:
            raise ValidationAppError("Edited statement cannot be empty.")
        # Keep original_statement and original verbatim quotes untouched.
        finding.statement = cleaned
        finding.is_user_edited = True
        finding.review_status = "edited"
    elif action == "reclassify":
        if kind is None and certainty is None:
            raise ValidationAppError("Provide a new kind or certainty to reclassify.")
        if kind is not None:
            finding.kind = kind
        if certainty is not None:
            if certainty == "missing" and finding.quotes:
                raise ValidationAppError(
                    "Findings with quotations cannot be reclassified as missing."
                )
            if certainty in {"confirmed", "unclear"} and not finding.quotes:
                raise ValidationAppError(
                    "Confirmed or unclear findings must have a verbatim quotation."
                )
            finding.certainty = certainty
        finding.review_status = "reclassified"
    elif action == "reject":
        finding.review_status = "rejected"
    else:
        raise ValidationAppError(f"Unsupported review action: {action}.")

    finding.version += 1
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="finding",
        entity_id=finding.id,
        action=f"reviewed_{action}",
        metadata={
            "review_status": finding.review_status,
            "is_user_edited": finding.is_user_edited,
            "version": finding.version,
        },
    )
    db.commit()
    db.refresh(finding)
    return finding


def create_manual_finding(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID,
    kind: str,
    certainty: str,
    statement: str,
    quote: str | None = None,
) -> Finding:
    """Allow a user to add a finding manually while still enforcing quote rules."""
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    req = requests_service.get_request(
        db,
        owner_id=owner_id,
        project_id=project_id,
        request_id=request_id,
    )
    cleaned_statement = statement.strip()
    if not cleaned_statement:
        raise ValidationAppError("Statement cannot be empty.")

    candidate_quotes = [quote] if (quote and quote.strip()) else []
    validation = validate_finding_quotes(
        raw_text=req.raw_text,
        kind=kind,
        certainty=certainty,
        candidate_quotes=candidate_quotes,
    )
    if validation.validation_status != "accepted":
        raise ValidationAppError(
            f"Quote check failed: {validation.rejection_reason}.",
            details={"reason": validation.rejection_reason},
        )

    dedup_raw = f"manual::{kind}::{certainty}::{cleaned_statement.lower()}::{uuid.uuid4().hex}"
    dedup_key = hashlib.sha256(dedup_raw.encode("utf-8")).hexdigest()
    quote_rows = [
        (q.quote_text, q.start_offset, q.end_offset, q.role) for q in validation.matched_quotes
    ]
    finding = pipeline_repo.create_finding_with_quotes(
        db,
        owner_id=owner_id,
        project_id=project_id,
        request_id=request_id,
        job_id=None,
        kind=kind,
        certainty=certainty,
        statement=cleaned_statement,
        dedup_key=dedup_key,
        validation_status="accepted",
        rejection_reason=None,
        quotes=quote_rows,
        is_user_added=True,
    )
    finding.review_status = "confirmed"
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="finding",
        entity_id=finding.id,
        action="created_manual",
        metadata={"kind": kind, "certainty": certainty},
    )
    db.commit()
    return get_finding_for_owner(
        db,
        owner_id=owner_id,
        project_id=project_id,
        finding_id=finding.id,
    )
