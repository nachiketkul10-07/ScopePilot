"""Phase 3 ORM models: Contextual Decision Discovery decisions and trigger quotations."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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

DECISION_BASES = ("ai_suggested", "domain_rule", "user_added")
DECISION_PRIORITIES = ("clarify_now", "decide_later")
DECISION_STATUSES = ("open", "resolved", "reopened")
DECISION_VALIDATION_STATUSES = ("accepted", "critic_removed", "rejected")
DECISION_REVIEW_STATUSES = ("pending", "accepted", "edited", "dismissed", "not_applicable")


class Decision(Base):
    """Open product/scope decision discovered via CDD, domain rules, or manual entry."""

    __tablename__ = "decisions"
    __table_args__ = (
        UniqueConstraint("request_id", "dedup_key", name="uq_decisions_request_dedup"),
        CheckConstraint(
            "basis IN ('ai_suggested', 'domain_rule', 'user_added')",
            name="valid_decision_basis",
        ),
        CheckConstraint(
            "priority IN ('clarify_now', 'decide_later')",
            name="valid_decision_priority",
        ),
        CheckConstraint(
            "status IN ('open', 'resolved', 'reopened')",
            name="valid_decision_status",
        ),
        CheckConstraint(
            "validation_status IN ('accepted', 'critic_removed', 'rejected')",
            name="valid_decision_validation_status",
        ),
        CheckConstraint(
            "review_status IN ('pending', 'accepted', 'edited', 'dismissed', 'not_applicable')",
            name="valid_decision_review_status",
        ),
        Index("ix_decisions_owner_project", "owner_id", "project_id"),
        Index("ix_decisions_request_validation", "request_id", "validation_status"),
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
    decision_text: Mapped[str] = mapped_column(Text, nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[list[str]] = mapped_column(JSONPayload, nullable=False, default=list)
    why_it_matters: Mapped[str] = mapped_column(Text, nullable=False)
    affected_labels_json: Mapped[list[str]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    blocking: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    basis: Mapped[str] = mapped_column(String(24), nullable=False, default="ai_suggested")
    domain_rule_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    priority: Mapped[str] = mapped_column(String(24), nullable=False, default="decide_later")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    selected_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    validation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="accepted")
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    dismiss_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dedup_key: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    triggers: Mapped[list[DecisionTrigger]] = relationship(
        back_populates="decision",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DecisionTrigger.start_offset",
    )


class DecisionTrigger(Base):
    """Verbatim trigger quote showing why a decision arose (not that the client asked for it)."""

    __tablename__ = "decision_triggers"
    __table_args__ = (
        CheckConstraint("start_offset >= 0 AND end_offset > start_offset", name="valid_offsets"),
        Index("ix_decision_triggers_decision", "decision_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    decision_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("decisions.id", ondelete="CASCADE"),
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

    decision: Mapped[Decision] = relationship(back_populates="triggers")
