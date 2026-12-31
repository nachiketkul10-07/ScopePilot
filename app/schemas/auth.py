"""Authentication and account schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr = Field(examples=["alex@example.com"])
    password: str = Field(min_length=12, max_length=128, examples=["Correct-Horse-Battery-99"])


class LoginRequest(BaseModel):
    email: EmailStr = Field(examples=["alex@example.com"])
    password: str = Field(min_length=1, max_length=128, examples=["Correct-Horse-Battery-99"])


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    daily_ai_limit: int
    created_at: datetime


class AuthSessionResponse(BaseModel):
    user: UserRead
    csrf_token: str
