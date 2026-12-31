"""Authenticated workspace identity."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.entities import User


@dataclass(frozen=True)
class WorkspaceContext:
    user: User
