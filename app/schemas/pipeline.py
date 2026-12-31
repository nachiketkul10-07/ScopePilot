"""Pydantic schemas for requests, jobs, findings, quotes, and LLM extraction outputs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ExtractKind = Literal[
    "goal",
    "feature",
    "deliverable",
    "constraint",
    "date",
    "responsibility",
    "dependency",
    "acceptance_criteria",
]
AnalyzeKind = Literal["vague_wording", "missing_info", "contradiction", "duplicate"]
FindingKind = Literal[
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
]
CertaintyLevel = Literal["confirmed", "unclear", "missing"]


# --- LLM structured output DTOs (strictly validated with Pydantic) ---


class ExtractedItemDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: ExtractKind
    certainty: Literal["confirmed", "unclear"]
    statement: str = Field(min_length=1, max_length=600)
    quote: str = Field(
        min_length=1,
        max_length=1000,
        description="Exact verbatim quote copied word for word from the client request.",
    )


class ExtractionOutputDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ExtractedItemDTO] = Field(default_factory=list, max_length=60)


class AnalysisItemDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: AnalyzeKind
    certainty: CertaintyLevel
    statement: str = Field(min_length=1, max_length=600)
    quotes: list[str] = Field(
        default_factory=list,
        max_length=2,
        description=(
            "Empty list for missing certainty. One verbatim quote for vague_wording/duplicate. "
            "Two verbatim quotes for contradiction."
        ),
    )


class AnalysisOutputDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AnalysisItemDTO] = Field(default_factory=list, max_length=40)


# --- API request/response schemas ---


class ClientRequestCreate(BaseModel):
    raw_text: str = Field(
        min_length=1, examples=["We need a website to order custom cakes online."]
    )


class ClientRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    sequence_no: int
    raw_text: str
    sha256: str
    created_at: datetime


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    request_id: uuid.UUID | None
    job_type: str
    status: str
    stage: str
    attempt_count: int
    max_attempts: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None


class RequestSubmissionResponse(BaseModel):
    request: ClientRequestRead
    job: JobRead


class FindingQuoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    quote_text: str
    start_offset: int
    end_offset: int
    role: str


class FindingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    request_id: uuid.UUID
    kind: str
    certainty: str
    statement: str
    original_statement: str
    is_user_edited: bool
    is_user_added: bool
    validation_status: str
    rejection_reason: str | None
    review_status: str
    version: int
    created_at: datetime
    updated_at: datetime
    quotes: list[FindingQuoteRead] = Field(default_factory=list)


class ProfileSummaryRead(BaseModel):
    key: str
    name: str
    description: str
    checklist_count: int
    domain_rule_count: int
