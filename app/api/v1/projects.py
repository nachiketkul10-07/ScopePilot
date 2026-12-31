"""JSON API owner-scoped project endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import require_workspace
from app.db.session import get_db
from app.schemas.common import PageMeta, PaginatedResponse
from app.schemas.projects import ProjectCreate, ProjectRead, ProjectUpdate
from app.services import projects as projects_service
from app.services.workspace import WorkspaceContext

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=PaginatedResponse[ProjectRead])
def list_projects(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ProjectRead]:
    """List projects owned by the current user."""
    items, total = projects_service.list_projects(
        db,
        owner_id=ctx.user.id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[ProjectRead.model_validate(p) for p in items],
        page=PageMeta(total=total, limit=limit, offset=offset),
    )


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> ProjectRead:
    """Create a new project owned by the current user."""
    project = projects_service.create_project(
        db,
        owner_id=ctx.user.id,
        title=payload.title,
        profile_key=payload.profile_key,
    )
    return ProjectRead.model_validate(project)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> ProjectRead:
    """Fetch a single project owned by the current user."""
    project = projects_service.get_project(db, owner_id=ctx.user.id, project_id=project_id)
    return ProjectRead.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> ProjectRead:
    """Update a project using optimistic locking."""
    update_profile = "profile_key" in payload.model_fields_set
    project = projects_service.update_project(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        expected_version=payload.version,
        title=payload.title,
        profile_key=payload.profile_key,
        update_profile=update_profile,
    )
    return ProjectRead.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    """Permanently delete a project and all derived data."""
    projects_service.delete_project(db, owner_id=ctx.user.id, project_id=project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
