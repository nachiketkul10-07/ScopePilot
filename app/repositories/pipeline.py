"""Owner-scoped repositories for requests, jobs, findings, and quotes."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.pipeline import ClientRequest, Finding, FindingQuote, Job

# --- Client requests (immutable) ---


def next_sequence_no(db: Session, *, project_id: uuid.UUID) -> int:
    stmt = select(func.max(ClientRequest.sequence_no)).where(ClientRequest.project_id == project_id)
    current = db.execute(stmt).scalar_one()
    return 1 if current is None else int(current) + 1


def create_client_request(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    sequence_no: int,
    raw_text: str,
    sha256: str,
) -> ClientRequest:
    row = ClientRequest(
        owner_id=owner_id,
        project_id=project_id,
        sequence_no=sequence_no,
        raw_text=raw_text,
        sha256=sha256,
    )
    db.add(row)
    db.flush()
    return row


def list_requests_for_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> list[ClientRequest]:
    stmt = (
        select(ClientRequest)
        .where(ClientRequest.owner_id == owner_id, ClientRequest.project_id == project_id)
        .order_by(ClientRequest.sequence_no.asc())
    )
    return list(db.execute(stmt).scalars().all())


def get_request_for_owner(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID,
) -> ClientRequest | None:
    stmt = select(ClientRequest).where(
        ClientRequest.id == request_id,
        ClientRequest.project_id == project_id,
        ClientRequest.owner_id == owner_id,
    )
    return db.execute(stmt).scalar_one_or_none()


# --- Jobs ---


def get_job_by_idempotency_key(db: Session, idempotency_key: str) -> Job | None:
    return db.execute(
        select(Job).where(Job.idempotency_key == idempotency_key)
    ).scalar_one_or_none()


def create_job(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID | None,
    job_type: str,
    idempotency_key: str,
    max_attempts: int,
    run_after: datetime,
    payload: dict[str, Any] | None = None,
) -> Job:
    job = Job(
        owner_id=owner_id,
        project_id=project_id,
        request_id=request_id,
        job_type=job_type,
        idempotency_key=idempotency_key,
        status="queued",
        stage="queued",
        max_attempts=max_attempts,
        run_after=run_after,
        payload_json=payload or {},
    )
    db.add(job)
    db.flush()
    return job


def list_jobs_for_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> list[Job]:
    stmt = (
        select(Job)
        .where(Job.owner_id == owner_id, Job.project_id == project_id)
        .order_by(Job.created_at.desc())
    )
    return list(db.execute(stmt).scalars().all())


def get_job_for_owner(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    job_id: uuid.UUID,
) -> Job | None:
    stmt = select(Job).where(
        Job.id == job_id,
        Job.project_id == project_id,
        Job.owner_id == owner_id,
    )
    return db.execute(stmt).scalar_one_or_none()


def claim_next_job(db: Session, *, worker_id: str, now: datetime) -> Job | None:
    """Atomically claim the oldest ready queued job using FOR UPDATE SKIP LOCKED on PostgreSQL."""
    dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"
    stmt = (
        select(Job)
        .where(and_(Job.status == "queued", Job.run_after <= now))
        .order_by(Job.created_at.asc())
        .limit(1)
    )
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    job = db.execute(stmt).scalar_one_or_none()
    if job is None:
        return None

    if dialect_name != "postgresql":
        # Atomic compare-and-swap update for SQLite tests where SKIP LOCKED is unsupported.
        updated = db.execute(
            update(Job)
            .where(and_(Job.id == job.id, Job.status == "queued"))
            .values(
                status="running",
                locked_at=now,
                locked_by=worker_id,
                attempt_count=Job.attempt_count + 1,
                updated_at=now,
            )
        )
        if getattr(updated, "rowcount", 0) != 1:
            db.rollback()
            return None
        db.commit()
        db.refresh(job)
        return job

    job.status = "running"
    job.locked_at = now
    job.locked_by = worker_id
    job.attempt_count += 1
    job.updated_at = now
    db.commit()
    db.refresh(job)
    return job


def list_stuck_running_jobs(db: Session, *, stale_before: datetime) -> list[Job]:
    stmt = select(Job).where(
        and_(
            Job.status == "running",
            Job.locked_at.is_not(None),
            Job.locked_at < stale_before,
        )
    )
    return list(db.execute(stmt).scalars().all())


# --- Findings & quotes ---


def get_finding_by_dedup_key(
    db: Session,
    *,
    request_id: uuid.UUID,
    dedup_key: str,
) -> Finding | None:
    stmt = (
        select(Finding)
        .options(selectinload(Finding.quotes))
        .where(Finding.request_id == request_id, Finding.dedup_key == dedup_key)
    )
    return db.execute(stmt).scalar_one_or_none()


def list_findings_for_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID | None = None,
    include_rejected: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Finding], int]:
    filters = [Finding.owner_id == owner_id, Finding.project_id == project_id]
    if request_id is not None:
        filters.append(Finding.request_id == request_id)
    if not include_rejected:
        filters.append(Finding.validation_status == "accepted")

    total = int(db.execute(select(func.count(Finding.id)).where(*filters)).scalar_one())
    items_stmt = (
        select(Finding)
        .options(selectinload(Finding.quotes))
        .where(*filters)
        .order_by(Finding.created_at.asc())
        .limit(limit)
        .offset(offset)
    )
    items = list(db.execute(items_stmt).scalars().all())
    return items, total


def create_finding_with_quotes(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID,
    job_id: uuid.UUID | None,
    kind: str,
    certainty: str,
    statement: str,
    dedup_key: str,
    validation_status: str,
    rejection_reason: str | None,
    quotes: list[tuple[str, int, int, str]],
    is_user_added: bool = False,
) -> Finding:
    finding = Finding(
        owner_id=owner_id,
        project_id=project_id,
        request_id=request_id,
        job_id=job_id,
        kind=kind,
        certainty=certainty,
        statement=statement,
        original_statement=statement,
        is_user_edited=False,
        is_user_added=is_user_added,
        dedup_key=dedup_key,
        validation_status=validation_status,
        rejection_reason=rejection_reason,
        review_status="pending",
    )
    db.add(finding)
    db.flush()
    for quote_text, start_offset, end_offset, role in quotes:
        db.add(
            FindingQuote(
                finding_id=finding.id,
                request_id=request_id,
                quote_text=quote_text,
                start_offset=start_offset,
                end_offset=end_offset,
                role=role,
            )
        )
    db.flush()
    return finding
