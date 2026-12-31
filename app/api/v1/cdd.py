"""JSON API endpoints for Contextual Decision Discovery (CDD)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_workspace
from app.config import Settings, get_settings
from app.db.session import get_db
from app.repositories import cdd as cdd_repo
from app.schemas.cdd import (
    CDDRunRequest,
    DecisionManualCreate,
    DecisionRead,
    DecisionReviewUpdate,
)
from app.schemas.common import PageMeta, PaginatedResponse
from app.schemas.pipeline import JobRead
from app.services import cdd as cdd_service
from app.services import projects as projects_service
from app.services.workspace import WorkspaceContext

router = APIRouter(tags=["decisions"])


@router.post(
    "/projects/{project_id}/cdd/run",
    response_model=JobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def run_cdd(
    project_id: uuid.UUID,
    payload: CDDRunRequest | None = None,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> JobRead:
    """Enqueue Contextual Decision Discovery on human-reviewed findings."""
    req_id = payload.request_id if payload is not None else None
    job = cdd_service.enqueue_cdd_job(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        request_id=req_id,
        settings=settings,
    )
    return JobRead.model_validate(job)


@router.get(
    "/projects/{project_id}/decisions",
    response_model=PaginatedResponse[DecisionRead],
)
def list_decisions(
    project_id: uuid.UUID,
    request_id: uuid.UUID | None = Query(default=None),
    include_removed: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DecisionRead]:
    """List decisions. Trigger quotations show origin only, not client requests."""
    projects_service.get_project(db, owner_id=ctx.user.id, project_id=project_id)
    items, total = cdd_repo.list_decisions_for_project(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        request_id=request_id,
        include_removed=include_removed,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[DecisionRead.model_validate(d) for d in items],
        page=PageMeta(total=total, limit=limit, offset=offset),
    )


@router.post(
    "/projects/{project_id}/decisions",
    response_model=DecisionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_decision(
    project_id: uuid.UUID,
    payload: DecisionManualCreate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> DecisionRead:
    """Add a decision manually (basis='user_added' enforced by code)."""
    decision = cdd_service.create_manual_decision(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        request_id=payload.request_id,
        decision_text=payload.decision_text,
        options=payload.options,
        why_it_matters=payload.why_it_matters,
        affects=payload.affects,
        blocking=payload.blocking,
        trigger_quote=payload.trigger_quote,
    )
    return DecisionRead.model_validate(decision)


@router.patch(
    "/projects/{project_id}/decisions/{decision_id}",
    response_model=DecisionRead,
)
def review_decision(
    project_id: uuid.UUID,
    decision_id: uuid.UUID,
    payload: DecisionReviewUpdate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> DecisionRead:
    """Accept, edit, dismiss (reason required), mark not applicable, or record answer."""
    decision = cdd_service.review_decision(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        decision_id=decision_id,
        action=payload.action,
        expected_version=payload.version,
        decision_text=payload.decision_text,
        options=payload.options,
        why_it_matters=payload.why_it_matters,
        affects=payload.affects,
        blocking=payload.blocking,
        dismiss_reason=payload.dismiss_reason,
        selected_answer=payload.selected_answer,
        answer_note=payload.answer_note,
        answer_source=payload.answer_source,
    )
    return DecisionRead.model_validate(decision)
