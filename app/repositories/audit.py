"""Owner-scoped audit event repository."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import AuditEvent


def create(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID | None,
    entity_type: str,
    entity_id: uuid.UUID | None,
    action: str,
    metadata: dict[str, Any] | None = None,
    request_id_header: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        owner_id=owner_id,
        project_id=project_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        metadata_json=metadata or {},
        request_id_header=request_id_header,
    )
    db.add(event)
    db.flush()
    return event


def list_for_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    limit: int,
    offset: int,
) -> tuple[list[AuditEvent], int]:
    total_stmt = select(func.count(AuditEvent.id)).where(
        AuditEvent.owner_id == owner_id,
        AuditEvent.project_id == project_id,
    )
    total = int(db.execute(total_stmt).scalar_one())
    items_stmt = (
        select(AuditEvent)
        .where(AuditEvent.owner_id == owner_id, AuditEvent.project_id == project_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    items = list(db.execute(items_stmt).scalars().all())
    return items, total
