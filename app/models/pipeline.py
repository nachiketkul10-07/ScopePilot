"""Phase 2 ORM models: AI usage, immutable client requests, jobs, AI calls, findings, quotes."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import AwareDateTime, Base, JSONPayload, utcnow

FINDING_KINDS = (
    "goal",
    "feature",
    "deliverable",
    "constraint",
    "date",
    "responsibility",
    "dependency",
    "acceptance_criteria",
    "vague_wording",
    "missing_info",
    "contradiction",
    "duplicate",
)
CERTAINTY_LEVELS = ("confirmed", "unclear", "missing")
VALIDATION_STATUSES = ("accepted", "rejected")
FINDING_REVIEW_STATUSES = ("pending", "confirmed", "edited", "reclassified", "rejected")
QUOTE_ROLES = ("primary", "contradicting_a", "contradicting_b")
JOB_STATUSES = ("queued", "running", "succeeded", "failed")
JOB_TYPES = ("analyze_request", "run_cdd", "analyze_change")
AI_OUTCOMES = ("succeeded", "repaired", "invalid_output", "timeout", "rate_limited", "error")


class AIUsageDaily(Base):
    __tablename__ = "ai_usage_daily"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    usage_date: Mapped[date] = mapped_column(Date, primary_key=True)
    call_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ClientRequest(Base):
    """Immutable verbatim client request text stored exactly as pasted."""

    __tablename__ = "client_requests"
    __table_args__ = (
        UniqueConstraint("project_id", "sequence_no", name="uq_client_requests_project_seq"),
        Index("ix_client_requests_owner_project", "owner_id", "project_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)


class Job(Base):
    """PostgreSQL-backed background job row claimed via FOR UPDATE SKIP LOCKED."""

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="valid_job_status",
        ),
        CheckConstraint(
            "job_type IN ('analyze_request', 'run_cdd', 'analyze_change')",
            name="valid_job_type",
        ),
        Index("ix_jobs_status_run_after", "status", "run_after"),
        Index("ix_jobs_owner_project", "owner_id", "project_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("client_requests.id", ondelete="CASCADE"),
        nullable=True,
    )
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    stage: Mapped[str] = mapped_column(String(40), nullable=False, default="queued")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    run_after: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)
    locked_at: Mapped[datetime | None] = mapped_column(AwareDateTime, nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONPayload, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
    finished_at: Mapped[datetime | None] = mapped_column(AwareDateTime, nullable=True)


class AICall(Base):
    """Audit metadata for every LLM call (no raw client text or full response stored)."""

    __tablename__ = "ai_calls"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('succeeded', 'repaired', 'invalid_output', 'timeout', "
            "'rate_limited', 'error')",
            name="valid_ai_outcome",
        ),
        Index("ix_ai_calls_owner_created", "owner_id", "created_at"),
        Index("ix_ai_calls_job", "job_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    stage: Mapped[str] = mapped_column(String(40), nullable=False)
    prompt_name: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)


class Finding(Base):
    """Extracted or analysed requirement finding, validated and human-reviewable."""

    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint("request_id", "dedup_key", name="uq_findings_request_dedup"),
        CheckConstraint(
            "certainty IN ('confirmed', 'unclear', 'missing')",
            name="valid_finding_certainty",
        ),
        CheckConstraint(
            "validation_status IN ('accepted', 'rejected')",
            name="valid_finding_validation_status",
        ),
        CheckConstraint(
            "review_status IN ('pending', 'confirmed', 'edited', 'reclassified', 'rejected')",
            name="valid_finding_review_status",
        ),
        Index("ix_findings_owner_project", "owner_id", "project_id"),
        Index("ix_findings_request_validation", "request_id", "validation_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("client_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    certainty: Mapped[str] = mapped_column(String(16), nullable=False)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    original_statement: Mapped[str] = mapped_column(Text, nullable=False)
    is_user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_user_added: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dedup_key: Mapped[str] = mapped_column(String(64), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(16), nullable=False, default="accepted")
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    quotes: Mapped[list[FindingQuote]] = relationship(
        back_populates="finding",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="FindingQuote.start_offset",
    )


class FindingQuote(Base):
    """Verbatim quotation matched in code with code-computed Unicode character offsets."""

    __tablename__ = "finding_quotes"
    __table_args__ = (
        CheckConstraint(
            "role IN ('primary', 'contradicting_a', 'contradicting_b')",
            name="valid_quote_role",
        ),
        CheckConstraint("start_offset >= 0 AND end_offset > start_offset", name="valid_offsets"),
        Index("ix_finding_quotes_finding", "finding_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    finding_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("client_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    quote_text: Mapped[str] = mapped_column(Text, nullable=False)
    start_offset: Mapped[int] = mapped_column(Integer, nullable=False)
    end_offset: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="primary")

    finding: Mapped[Finding] = relationship(back_populates="quotes")
