"""Pydantic schemas and LLM DTOs for scope change comparison."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.pipeline import ClientRequestRead, JobRead

ChangeType = Literal["added", "changed", "removed", "contradicting", "no_change"]


# --- LLM structured output DTOs ---


class ChangeCandidateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_type: ChangeType
    baseline_ref: str | None = Field(default=None, max_length=300)
    summary: str = Field(min_length=3, max_length=600)
    quote: str | None = Field(
        default=None,
        max_length=1000,
        description=(
            "Exact verbatim quote from the follow-up client message. Required for "
            "added, changed, removed, and contradicting items."
        ),
    )
    reopens_decision_text: str | None = Field(default=None, max_length=400)


class ChangeComparisonOutputDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ChangeCandidateDTO] = Field(default_factory=list, max_length=40)


# --- API schemas ---


class ChangeSubmitRequest(BaseModel):
    raw_text: str = Field(
        min_length=1,
        examples=["Actually, we also need gift cards and please drop Saturday pickup."],
    )
    baseline_id: uuid.UUID | None = None


class ChangeItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    change_type: str
    baseline_ref: str | None
    summary: str
    quote_text: str | None
    start_offset: int | None
    end_offset: int | None
    validation_status: str
    rejection_reason: str | None
    review_status: str
    reopened_decision_id: uuid.UUID | None
    version: int


class ChangeAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    baseline_id: uuid.UUID
    request_id: uuid.UUID
    job_id: uuid.UUID | None
    new_decision_ids_json: list[str]
    reopened_decision_ids_json: list[str]
    created_at: datetime
    items: list[ChangeItemRead] = Field(default_factory=list)


class ChangeSubmitResponse(BaseModel):
    request: ClientRequestRead
    job: JobRead
    baseline_id: uuid.UUID


class ChangeItemReviewUpdate(BaseModel):
    review_status: Literal["accepted", "dismissed"]
    version: int = Field(ge=1)
