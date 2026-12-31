"""JSON API endpoint for owner-scoped project audit history."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import require_workspace
from app.db.session import get_db
from app.repositories import audit as audit_repo
from app.schemas.common import PageMeta, PaginatedResponse
from app.services import projects as projects_service
from app.services.workspace import WorkspaceContext

router = APIRouter(tags=["audit"])


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID | None
    entity_type: str
    entity_id: uuid.UUID | None
    action: str
    metadata_json: dict[str, Any]
    request_id_header: str | None
    created_at: datetime


@router.get(
    "/projects/{project_id}/audit",
    response_model=PaginatedResponse[AuditEventRead],
)
def list_project_audit(
    project_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditEventRead]:
    """List human actions and lifecycle audit events for a project (no raw client text)."""
    projects_service.get_project(db, owner_id=ctx.user.id, project_id=project_id)
    items, total = audit_repo.list_for_project(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[AuditEventRead.model_validate(ev) for ev in items],
        page=PageMeta(total=total, limit=limit, offset=offset),
    )
