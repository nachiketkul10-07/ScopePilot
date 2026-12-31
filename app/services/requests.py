"""Immutable client request capture service."""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import NotFoundError, ValidationAppError
from app.models.pipeline import ClientRequest, Job
from app.repositories import pipeline as pipeline_repo
from app.services import audit as audit_service
from app.services import jobs as jobs_service
from app.services import projects as projects_service


def submit_request(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    raw_text: str,
    settings: Settings,
) -> tuple[ClientRequest, Job]:
    """Store raw client text verbatim (never altered) and idempotently enqueue analysis."""
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)

    if not raw_text or not raw_text.strip():
        raise ValidationAppError("Client request text cannot be empty.")
    if len(raw_text) > settings.max_request_chars:
        raise ValidationAppError(
            f"Client request exceeds maximum length of {settings.max_request_chars} characters."
        )

    # Store raw_text byte-for-byte without stripping or normalizing!
    digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    sequence_no = pipeline_repo.next_sequence_no(db, project_id=project_id)
    req = pipeline_repo.create_client_request(
        db,
        owner_id=owner_id,
        project_id=project_id,
        sequence_no=sequence_no,
        raw_text=raw_text,
        sha256=digest,
    )
    job = jobs_service.enqueue_job(
        db,
        owner_id=owner_id,
        project_id=project_id,
        request_id=req.id,
        job_type="analyze_request",
        idempotency_key=f"analyze_request:{req.id}:v1",
        max_attempts=settings.job_max_attempts,
        commit=False,
    )
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="client_request",
        entity_id=req.id,
        action="submitted",
        metadata={"sequence_no": sequence_no, "char_count": len(raw_text), "sha256": digest[:16]},
    )
    db.commit()
    db.refresh(req)
    db.refresh(job)
    return req, job


def list_requests(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> list[ClientRequest]:
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    return pipeline_repo.list_requests_for_project(
        db,
        owner_id=owner_id,
        project_id=project_id,
    )


def get_request(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID,
) -> ClientRequest:
    req = pipeline_repo.get_request_for_owner(
        db,
        owner_id=owner_id,
        project_id=project_id,
        request_id=request_id,
    )
    if req is None:
        raise NotFoundError("Client request")
    return req
