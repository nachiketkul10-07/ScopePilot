"""Pydantic schemas for finding review and Contextual Decision Discovery (CDD)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.pipeline import CertaintyLevel, FindingKind

# --- Finding review & manual addition ---


class FindingReviewUpdate(BaseModel):
    action: Literal["confirm", "edit", "reclassify", "reject"]
    statement: str | None = Field(default=None, min_length=1, max_length=600)
    kind: FindingKind | None = None
    certainty: CertaintyLevel | None = None
    version: int = Field(ge=1)


class FindingManualCreate(BaseModel):
    kind: FindingKind
    certainty: CertaintyLevel
    statement: str = Field(min_length=1, max_length=600)
    request_id: uuid.UUID
    quote: str | None = Field(default=None, max_length=1000)


# --- CDD LLM structured output DTOs ---


class CDDCandidateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(min_length=5, max_length=400)
    triggers: list[str] = Field(min_length=1, max_length=4)
    options: list[str] = Field(min_length=2, max_length=6)
    why_it_matters: str = Field(min_length=3, max_length=400)
    affects: list[str] = Field(min_length=1, max_length=6)
    blocking: bool


class CDDProposeOutputDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidates: list[CDDCandidateDTO] = Field(default_factory=list, max_length=10)


class CDDCriticKeptDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_index: int = Field(ge=0)
    decision: str = Field(min_length=5, max_length=400)
    triggers: list[str] = Field(min_length=1, max_length=4)
    options: list[str] = Field(min_length=2, max_length=6)
    why_it_matters: str = Field(min_length=3, max_length=400)
    affects: list[str] = Field(min_length=1, max_length=6)
    blocking: bool
    merged_from_indices: list[int] = Field(default_factory=list)


class CDDCriticRemovedDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_index: int = Field(ge=0)
    reason: str = Field(min_length=3, max_length=300)


class CDDCriticOutputDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kept: list[CDDCriticKeptDTO] = Field(default_factory=list, max_length=10)
    removed: list[CDDCriticRemovedDTO] = Field(default_factory=list, max_length=20)


# --- Decision API schemas ---


class DecisionTriggerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    quote_text: str
    start_offset: int
    end_offset: int


class DecisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    request_id: uuid.UUID
    decision_text: str
    original_text: str
    options_json: list[str]
    why_it_matters: str
    affected_labels_json: list[str]
    blocking: bool
    basis: str
    domain_rule_id: str | None
    priority: str
    status: str
    selected_answer: str | None
    answer_note: str | None
    answer_source: str | None
    validation_status: str
    rejection_reason: str | None
    review_status: str
    dismiss_reason: str | None
    is_user_edited: bool
    version: int
    created_at: datetime
    updated_at: datetime
    triggers: list[DecisionTriggerRead] = Field(default_factory=list)


class CDDRunRequest(BaseModel):
    request_id: uuid.UUID | None = None


class DecisionManualCreate(BaseModel):
    request_id: uuid.UUID
    decision_text: str = Field(min_length=5, max_length=400)
    options: list[str] = Field(min_length=2, max_length=6)
    why_it_matters: str = Field(min_length=3, max_length=400)
    affects: list[str] = Field(min_length=1, max_length=6)
    blocking: bool = False
    trigger_quote: str | None = Field(default=None, max_length=1000)


class DecisionReviewUpdate(BaseModel):
    action: Literal["accept", "edit", "dismiss", "not_applicable", "answer"]
    decision_text: str | None = Field(default=None, min_length=5, max_length=400)
    options: list[str] | None = None
    why_it_matters: str | None = Field(default=None, min_length=3, max_length=400)
    affects: list[str] | None = None
    blocking: bool | None = None
    dismiss_reason: str | None = Field(default=None, max_length=400)
    selected_answer: str | None = Field(default=None, max_length=400)
    answer_note: str | None = Field(default=None, max_length=600)
    answer_source: Literal["client_confirmed", "user_confirmed"] | None = None
    version: int = Field(ge=1)
