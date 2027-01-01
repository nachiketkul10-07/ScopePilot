"""PostgreSQL-backed job queue service: idempotent enqueue, claim, retry, stuck recovery."""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.errors import ConflictError, NotFoundError
from app.models.pipeline import Job
from app.repositories import pipeline as pipeline_repo
from app.services import audit as audit_service

logger = logging.getLogger(__name__)


def enqueue_job(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID | None,
    job_type: str,
    idempotency_key: str,
    max_attempts: int = 3,
    payload: dict[str, Any] | None = None,
    commit: bool = True,
) -> Job:
    """Create a job idempotently; duplicate idempotency keys return the existing job."""
    existing = pipeline_repo.get_job_by_idempotency_key(db, idempotency_key)
    if existing is not None:
        return existing

    try:
        job = pipeline_repo.create_job(
            db,
            owner_id=owner_id,
            project_id=project_id,
            request_id=request_id,
            job_type=job_type,
            idempotency_key=idempotency_key,
            max_attempts=max_attempts,
            run_after=utcnow(),
            payload=payload,
        )
        if commit:
            db.commit()
            db.refresh(job)
        return job
    except IntegrityError:
        db.rollback()
        existing = pipeline_repo.get_job_by_idempotency_key(db, idempotency_key)
        if existing is not None:
            return existing
        raise


def list_jobs(db: Session, *, owner_id: uuid.UUID, project_id: uuid.UUID) -> list[Job]:
    return pipeline_repo.list_jobs_for_project(db, owner_id=owner_id, project_id=project_id)


def get_job(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    job_id: uuid.UUID,
) -> Job:
    job = pipeline_repo.get_job_for_owner(
        db,
        owner_id=owner_id,
        project_id=project_id,
        job_id=job_id,
    )
    if job is None:
        raise NotFoundError("Job")
    return job


def retry_failed_job(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    job_id: uuid.UUID,
) -> Job:
    """Allow a user to manually requeue a failed job safely (idempotent downstream)."""
    job = get_job(db, owner_id=owner_id, project_id=project_id, job_id=job_id)
    if job.status != "failed":
        raise ConflictError("Only failed jobs can be retried.", code="job_not_failed")
    now = utcnow()
    job.status = "queued"
    job.stage = "queued"
    job.attempt_count = 0
    job.error_code = None
    job.error_message = None
    job.locked_at = None
    job.locked_by = None
    job.finished_at = None
    job.run_after = now
    job.updated_at = now
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="job",
        entity_id=job.id,
        action="retried",
    )
    db.commit()
    db.refresh(job)
    return job


def claim_next_job(db: Session, *, worker_id: str) -> Job | None:
    return pipeline_repo.claim_next_job(db, worker_id=worker_id, now=utcnow())


def set_job_stage(db: Session, job: Job, stage: str) -> None:
    now = utcnow()
    job.stage = stage
    job.locked_at = now
    job.updated_at = now
    db.commit()


def mark_job_succeeded(db: Session, job: Job) -> None:
    now = utcnow()
    job.status = "succeeded"
    job.stage = "completed"
    job.locked_at = None
    job.locked_by = None
    job.error_code = None
    job.error_message = None
    job.finished_at = now
    job.updated_at = now
    db.commit()


def mark_job_failed(
    db: Session,
    job: Job,
    *,
    error_code: str,
    error_message: str,
    retryable: bool = False,
) -> None:
    now = utcnow()
    if retryable and job.attempt_count < job.max_attempts:
        delay_seconds = min(300, 5 * (2 ** max(0, job.attempt_count - 1)))
        job.status = "queued"
        job.stage = "retry_scheduled"
        job.run_after = now + timedelta(seconds=delay_seconds)
        job.error_code = error_code
        job.error_message = error_message
        job.locked_at = None
        job.locked_by = None
        job.updated_at = now
        db.commit()
        return

    job.status = "failed"
    job.stage = "failed"
    job.error_code = error_code
    job.error_message = error_message
    job.locked_at = None
    job.locked_by = None
    job.finished_at = now
    job.updated_at = now
    db.commit()


def release_job_lock(db: Session, job: Job) -> None:
    """Release an in-flight job on graceful shutdown so another worker can resume it."""
    now = utcnow()
    job.status = "queued"
    job.locked_at = None
    job.locked_by = None
    job.run_after = now
    job.updated_at = now
    db.commit()


def recover_stuck_jobs(db: Session, *, lease_seconds: int) -> int:
    """Recover jobs stuck in 'running' beyond the worker lease timeout."""
    now = utcnow()
    stale_before = now - timedelta(seconds=lease_seconds)
    stuck = pipeline_repo.list_stuck_running_jobs(db, stale_before=stale_before)
    recovered = 0
    for job in stuck:
        # The UI resumes an interrupted interactive run through its own
        # owner-scoped retry endpoint, which also publishes the work links.
        if job.locked_by == "interactive" or job.attempt_count >= job.max_attempts:
            job.status = "failed"
            job.stage = "failed"
            job.error_code = "worker_lease_expired"
            job.error_message = "Analysis timed out repeatedly while processing."
            job.finished_at = now
        else:
            job.status = "queued"
            job.stage = "recovered"
            job.run_after = now
        job.locked_at = None
        job.locked_by = None
        job.updated_at = now
        recovered += 1
    if recovered > 0:
        db.commit()
        logger.warning("recovered_stuck_jobs", extra={"count": recovered})
    return recovered
