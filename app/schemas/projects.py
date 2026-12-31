"""Project schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProfileKey = Literal["ecommerce", "booking", "education_portal"]


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200, examples=["Custom Bakery Website"])
    profile_key: ProfileKey | None = Field(default=None, examples=["ecommerce"])


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    profile_key: ProfileKey | None = None
    version: int = Field(ge=1, description="Expected current version for optimistic locking.")


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    profile_key: str | None
    version: int
    created_at: datetime
    updated_at: datetime
