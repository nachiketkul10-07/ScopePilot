"""Pydantic schemas for work items, dependency links, questions, brief, and baselines."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class WorkItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    source_finding_id: uuid.UUID | None = None


class WorkItemLinkCreate(BaseModel):
    decision_id: uuid.UUID
    work_item_id: uuid.UUID
    link_basis: Literal["ai_suggested", "domain_rule", "user_added"] = "user_added"


class WorkItemLinkReview(BaseModel):
    review_status: Literal["verified", "rejected"]
    version: int = Field(ge=1)


class LinkSummaryRead(BaseModel):
    id: uuid.UUID
    decision_id: uuid.UUID
    decision_text: str
    decision_status: str
    link_basis: str
    review_status: str
    version: int


class WorkItemStatusRead(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    is_user_added: bool
    computed_status: Literal["on_hold", "safe_to_start", "not_yet_reviewed"]
    explanation: str
    blocking_decisions: list[str]
    links: list[LinkSummaryRead]
    version: int


class QuestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    decision_id: uuid.UUID | None
    gap_finding_id: uuid.UUID | None
    prompt_text: str
    options_json: list[str]
    rank: int
    is_top_three: bool
    selected_answer: str | None
    answer_detail: str | None
    confirmed_by_human: bool
    version: int


class QuestionAnswerUpdate(BaseModel):
    selected_answer: str = Field(min_length=1, max_length=400)
    answer_detail: str | None = Field(default=None, max_length=600)
    confirmed_by_human: bool = True
    version: int = Field(ge=1)


class BriefDraftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    sections_json: list[dict[str, Any]]
    deliverables_json: list[dict[str, Any]]
    acceptance_criteria_json: list[dict[str, Any]]
    markdown_cache: str
    version: int
    updated_at: datetime


class BriefManualItemAdd(BaseModel):
    target: Literal["section", "deliverable", "acceptance_criteria"]
    text: str = Field(min_length=1, max_length=600)
    section_heading: str = Field(default="Scope statements", max_length=120)
    version: int = Field(ge=1)


class BaselineApproveRequest(BaseModel):
    change_summary: str | None = Field(default=None, max_length=400)


class BaselineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    baseline_number: int
    source_draft_version: int
    snapshot_json: dict[str, Any]
    markdown: str
    change_summary: str | None
    approved_at: datetime


class BaselineDiffRead(BaseModel):
    from_baseline: int
    to_baseline: int
    added: list[str]
    removed: list[str]
    unchanged_count: int
