"""Phase 5 ORM models: scope change analyses and individual change items."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import AwareDateTime, Base, JSONPayload, utcnow

CHANGE_TYPES = ("added", "changed", "removed", "contradicting", "no_change")
CHANGE_REVIEW_STATUSES = ("pending", "accepted", "dismissed")


class ChangeAnalysis(Base):
    """Comparison of a follow-up client message against an approved immutable baseline."""

    __tablename__ = "change_analyses"
    __table_args__ = (Index("ix_change_analyses_owner_project", "owner_id", "project_id"),)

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
    baseline_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("scope_baselines.id", ondelete="CASCADE"),
        nullable=False,
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("client_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    new_decision_ids_json: Mapped[list[str]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    reopened_decision_ids_json: Mapped[list[str]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)

    items: Mapped[list[ChangeItem]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ChangeItem.created_at",
    )


class ChangeItem(Base):
    """Single validated comparison item with verbatim quote from the follow-up message."""

    __tablename__ = "change_items"
    __table_args__ = (
        CheckConstraint(
            "change_type IN ('added', 'changed', 'removed', 'contradicting', 'no_change')",
            name="valid_change_type",
        ),
        CheckConstraint(
            "validation_status IN ('accepted', 'rejected')",
            name="valid_change_validation_status",
        ),
        CheckConstraint(
            "review_status IN ('pending', 'accepted', 'dismissed')",
            name="valid_change_review_status",
        ),
        Index("ix_change_items_analysis", "change_analysis_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    change_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("change_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    change_type: Mapped[str] = mapped_column(String(24), nullable=False)
    baseline_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    quote_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    validation_status: Mapped[str] = mapped_column(String(16), nullable=False, default="accepted")
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    reopened_decision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("decisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)

    analysis: Mapped[ChangeAnalysis] = relationship(back_populates="items")
