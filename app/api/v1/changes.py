"""JSON API endpoints for scope change comparison against approved baselines."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import require_workspace
from app.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.changes import (
    ChangeAnalysisRead,
    ChangeItemRead,
    ChangeItemReviewUpdate,
    ChangeSubmitRequest,
    ChangeSubmitResponse,
)
from app.schemas.pipeline import ClientRequestRead, JobRead
from app.services import changes as changes_service
from app.services.workspace import WorkspaceContext

router = APIRouter(tags=["changes"])


@router.post(
    "/projects/{project_id}/changes",
    response_model=ChangeSubmitResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_change(
    project_id: uuid.UUID,
    payload: ChangeSubmitRequest,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChangeSubmitResponse:
    """Store a follow-up message verbatim and enqueue change comparison vs approved baseline."""
    req, job, baseline = changes_service.submit_change_message(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        raw_text=payload.raw_text,
        settings=settings,
        baseline_id=payload.baseline_id,
    )
    return ChangeSubmitResponse(
        request=ClientRequestRead.model_validate(req),
        job=JobRead.model_validate(job),
        baseline_id=baseline.id,
    )


@router.get("/projects/{project_id}/changes", response_model=list[ChangeAnalysisRead])
def list_changes(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> list[ChangeAnalysisRead]:
    items = changes_service.list_change_analyses(db, owner_id=ctx.user.id, project_id=project_id)
    return [ChangeAnalysisRead.model_validate(a) for a in items]


@router.get(
    "/projects/{project_id}/changes/{analysis_id}",
    response_model=ChangeAnalysisRead,
)
def get_change(
    project_id: uuid.UUID,
    analysis_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> ChangeAnalysisRead:
    analysis = changes_service.get_change_analysis(
        db, owner_id=ctx.user.id, project_id=project_id, analysis_id=analysis_id
    )
    return ChangeAnalysisRead.model_validate(analysis)


@router.patch(
    "/projects/{project_id}/changes/{analysis_id}/items/{item_id}",
    response_model=ChangeItemRead,
)
def review_change_item(
    project_id: uuid.UUID,
    analysis_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: ChangeItemReviewUpdate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> ChangeItemRead:
    item = changes_service.review_change_item(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        analysis_id=analysis_id,
        item_id=item_id,
        review_status=payload.review_status,
        expected_version=payload.version,
    )
    return ChangeItemRead.model_validate(item)
