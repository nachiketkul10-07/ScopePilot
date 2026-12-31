"""Phase 4 ORM models: work items, dependency links, questions, brief drafts, baselines."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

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


class WorkItem(Base):
    __tablename__ = "work_items"
    __table_args__ = (Index("ix_work_items_owner_project", "owner_id", "project_id"),)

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
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_finding_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("findings.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_user_added: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    links: Mapped[list[DecisionWorkItemLink]] = relationship(
        back_populates="work_item",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DecisionWorkItemLink(Base):
    __tablename__ = "decision_work_item_links"
    __table_args__ = (
        UniqueConstraint("decision_id", "work_item_id", name="uq_link_decision_work_item"),
        CheckConstraint(
            "link_basis IN ('ai_suggested', 'domain_rule', 'user_added')",
            name="valid_link_basis",
        ),
        CheckConstraint(
            "review_status IN ('unverified', 'verified', 'rejected')",
            name="valid_link_review_status",
        ),
        Index("ix_links_owner_project", "owner_id", "project_id"),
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
    decision_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("decisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    work_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("work_items.id", ondelete="CASCADE"),
        nullable=False,
    )
    link_basis: Mapped[str] = mapped_column(String(24), nullable=False, default="ai_suggested")
    review_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unverified")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    work_item: Mapped[WorkItem] = relationship(back_populates="links")


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (Index("ix_questions_owner_project", "owner_id", "project_id"),)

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
    decision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("decisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    gap_finding_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("findings.id", ondelete="SET NULL"),
        nullable=True,
    )
    dedup_key: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_text: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[list[str]] = mapped_column(JSONPayload, nullable=False, default=list)
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    is_top_three: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    selected_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_by_human: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )


class BriefDraft(Base):
    """Editable current brief draft composed deterministically from reviewed data."""

    __tablename__ = "brief_drafts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    sections_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    deliverables_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    acceptance_criteria_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    markdown_cache: Mapped[str] = mapped_column(Text, nullable=False, default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        AwareDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )


class ScopeBaseline(Base):
    """Immutable, numbered approved scope baseline snapshot."""

    __tablename__ = "scope_baselines"
    __table_args__ = (
        UniqueConstraint("project_id", "baseline_number", name="uq_baseline_project_number"),
        Index("ix_baselines_owner_project", "owner_id", "project_id"),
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
    baseline_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_draft_version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONPayload, nullable=False)
    markdown: Mapped[str] = mapped_column(Text, nullable=False)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utcnow)
