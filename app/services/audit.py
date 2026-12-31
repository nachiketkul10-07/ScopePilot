"""Audit logging service (never stores secrets or raw client text)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.logging import request_id_ctx
from app.models.entities import AuditEvent
from app.repositories import audit as audit_repo


def record_event(
    db: Session,
    *,
    owner_id: uuid.UUID,
    entity_type: str,
    action: str,
    project_id: uuid.UUID | None = None,
    entity_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    req_id = request_id_ctx.get()
    return audit_repo.create(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        metadata=metadata,
        request_id_header=None if req_id == "-" else req_id,
    )
