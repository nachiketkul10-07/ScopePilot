import uuid
from datetime import datetime, timezone
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    requests: Mapped[List["RequestRecord"]] = relationship(back_populates="owner", cascade="all, delete-orphan")


class RequestRecord(Base):
    __tablename__ = "requests"
    __table_args__ = (
        Index("ix_requests_owner_created", "owner_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    client_name: Mapped[str] = mapped_column(String(200), nullable=False, default="Client")
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    profile: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, default="ecommerce")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="saved")
    engine_label: Mapped[str] = mapped_column(String(80), nullable=False, default="deterministic-rules-v1")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    owner: Mapped["User"] = relationship(back_populates="requests")
    findings: Mapped[List["Finding"]] = relationship(back_populates="request", cascade="all, delete-orphan")
    decisions: Mapped[List["Decision"]] = relationship(back_populates="request", cascade="all, delete-orphan")
    deliverables: Mapped[List["Deliverable"]] = relationship(back_populates="request", cascade="all, delete-orphan")
    jobs: Mapped[List["Job"]] = relationship(back_populates="request", cascade="all, delete-orphan")
    scope_versions: Mapped[List["ScopeVersion"]] = relationship(back_populates="request", cascade="all, delete-orphan")
    scope_changes: Mapped[List["ScopeChange"]] = relationship(back_populates="request", cascade="all, delete-orphan")


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint("request_id", "fingerprint", name="uq_findings_request_fingerprint"),
        Index("ix_findings_request_review", "request_id", "review_state"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(24), nullable=False, default="E-01")
    type: Mapped[str] = mapped_column(String(40), nullable=False)  # objective, deliverable, feature, constraint, date, responsibility
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # confirmed, unclear, missing
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    basis: Mapped[str] = mapped_column(String(24), nullable=False, default="rule")  # source, rule, ai, human
    review_state: Mapped[str] = mapped_column(String(24), nullable=False, default="suggested")  # suggested, confirmed, edited, dismissed, rejected
    contradiction: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    contradiction_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    fingerprint: Mapped[str] = mapped_column(String(128), nullable=False)
    row_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    request: Mapped["RequestRecord"] = relationship(back_populates="findings")
    spans: Mapped[List["EvidenceSpan"]] = relationship(back_populates="finding", cascade="all, delete-orphan")


class EvidenceSpan(Base):
    __tablename__ = "evidence_spans"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    finding_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("findings.id", ondelete="CASCADE"), nullable=False, index=True)
    start_pos: Mapped[int] = mapped_column(Integer, nullable=False)
    end_pos: Mapped[int] = mapped_column(Integer, nullable=False)
    quote: Mapped[str] = mapped_column(Text, nullable=False)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    finding: Mapped["Finding"] = relationship(back_populates="spans")


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(24), nullable=False, default="D-01")
    question: Mapped[str] = mapped_column(Text, nullable=False)
    why_it_matters: Mapped[str] = mapped_column(Text, nullable=False, default="")
    options: Mapped[List[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    basis: Mapped[str] = mapped_column(String(24), nullable=False, default="rule")  # source, rule, ai
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    review_state: Mapped[str] = mapped_column(String(24), nullable=False, default="open")  # candidate, open, answered, dismissed, not_applicable
    answer: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    request: Mapped["RequestRecord"] = relationship(back_populates="decisions")
    triggers: Mapped[List["DecisionTrigger"]] = relationship(back_populates="decision", cascade="all, delete-orphan")
    dependencies: Mapped[List["Dependency"]] = relationship(back_populates="decision", cascade="all, delete-orphan")


class DecisionTrigger(Base):
    __tablename__ = "decision_triggers"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    decision_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False, index=True)
    finding_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("findings.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    decision: Mapped["Decision"] = relationship(back_populates="triggers")


class Deliverable(Base):
    __tablename__ = "deliverables"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(24), nullable=False, default="DEL-01")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    readiness: Mapped[str] = mapped_column(String(24), nullable=False, default="safe")  # safe, on_hold, conditional
    blocked_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    active_workflow_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    request: Mapped["RequestRecord"] = relationship(back_populates="deliverables")
    dependencies: Mapped[List["Dependency"]] = relationship(back_populates="deliverable", cascade="all, delete-orphan")


class Dependency(Base):
    __tablename__ = "dependencies"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    decision_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False, index=True)
    deliverable_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("deliverables.id", ondelete="CASCADE"), nullable=False, index=True)
    basis: Mapped[str] = mapped_column(String(24), nullable=False, default="rule")  # rule, source, ai
    rule_version: Mapped[str] = mapped_column(String(40), nullable=False, default="cake_ecommerce_v1")
    blocks_when_open: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    effect_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    effect_by_option: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    decision: Mapped["Decision"] = relationship(back_populates="dependencies")
    deliverable: Mapped["Deliverable"] = relationship(back_populates="dependencies")


class ScopeVersion(Base):
    __tablename__ = "scope_versions"
    __table_args__ = (
        UniqueConstraint("request_id", "number", name="uq_scope_versions_request_number"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="Approved Scope Baseline")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="approved")  # approved, superseded
    items: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    approved_by: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id"), nullable=False)
    approver_name: Mapped[str] = mapped_column(String(200), nullable=False, default="Reviewer")
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    request: Mapped["RequestRecord"] = relationship(back_populates="scope_versions")
    acceptance_criteria: Mapped[List["AcceptanceCriterion"]] = relationship(back_populates="scope_version", cascade="all, delete-orphan")


class AcceptanceCriterion(Base):
    __tablename__ = "acceptance_criteria"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    scope_version_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("scope_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    finding_id: Mapped[Optional[str]] = mapped_column(Uuid(as_uuid=False), ForeignKey("findings.id", ondelete="SET NULL"), nullable=True)
    given_text: Mapped[str] = mapped_column(Text, nullable=False)
    when_text: Mapped[str] = mapped_column(Text, nullable=False)
    then_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="confirmed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    scope_version: Mapped["ScopeVersion"] = relationship(back_populates="acceptance_criteria")


class ScopeChange(Base):
    __tablename__ = "scope_changes"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    base_version_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("scope_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)  # addition, modification, removal, unchanged
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    before_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    verdict: Mapped[str] = mapped_column(String(24), nullable=False, default="proposed")  # proposed, accepted, rejected, deferred
    rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    applied_in_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    request: Mapped["RequestRecord"] = relationship(back_populates="scope_changes")


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")  # queued, running, done, failed
    step: Mapped[str] = mapped_column(String(120), nullable=False, default="Queued")
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    request: Mapped["RequestRecord"] = relationship(back_populates="jobs")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    actor_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    request_id: Mapped[Optional[str]] = mapped_column(Uuid(as_uuid=False), ForeignKey("requests.id", ondelete="CASCADE"), nullable=True, index=True)
    entity: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    before: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    after: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class AlignmentSessionRecord(Base):
    __tablename__ = "alignment_sessions"

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    freelancer_submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    client_submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
