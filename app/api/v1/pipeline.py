"""JSON API endpoints for client requests, jobs, findings, and project profiles."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_workspace
from app.config import Settings, get_settings
from app.db.session import get_db
from app.repositories import pipeline as pipeline_repo
from app.schemas.cdd import FindingManualCreate, FindingReviewUpdate
from app.schemas.common import PageMeta, PaginatedResponse
from app.schemas.pipeline import (
    ClientRequestCreate,
    ClientRequestRead,
    FindingRead,
    JobRead,
    ProfileSummaryRead,
    RequestSubmissionResponse,
)
from app.services import findings as findings_service
from app.services import jobs as jobs_service
from app.services import profiles as profiles_service
from app.services import projects as projects_service
from app.services import requests as requests_service
from app.services.workspace import WorkspaceContext

router = APIRouter(tags=["pipeline"])


@router.get("/profiles", response_model=list[ProfileSummaryRead])
def list_profiles(
    _ctx: WorkspaceContext = Depends(require_workspace),
) -> list[ProfileSummaryRead]:
    """List optional project profile checklists loaded from JSON data files."""
    profiles = profiles_service.load_all_profiles()
    return [
        ProfileSummaryRead(
            key=p.key,
            name=p.name,
            description=p.description,
            checklist_count=len(p.checklist),
            domain_rule_count=len(p.domain_rules),
        )
        for p in profiles.values()
    ]


@router.post(
    "/projects/{project_id}/requests",
    response_model=RequestSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_request(
    project_id: uuid.UUID,
    payload: ClientRequestCreate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RequestSubmissionResponse:
    """Store an immutable client request verbatim and enqueue analysis."""
    req, job = requests_service.submit_request(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        raw_text=payload.raw_text,
        settings=settings,
    )
    return RequestSubmissionResponse(
        request=ClientRequestRead.model_validate(req),
        job=JobRead.model_validate(job),
    )


@router.get("/projects/{project_id}/requests", response_model=list[ClientRequestRead])
def list_requests(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> list[ClientRequestRead]:
    items = requests_service.list_requests(db, owner_id=ctx.user.id, project_id=project_id)
    return [ClientRequestRead.model_validate(r) for r in items]


@router.get(
    "/projects/{project_id}/requests/{request_id}",
    response_model=ClientRequestRead,
)
def get_request(
    project_id: uuid.UUID,
    request_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> ClientRequestRead:
    req = requests_service.get_request(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        request_id=request_id,
    )
    return ClientRequestRead.model_validate(req)


@router.get("/projects/{project_id}/jobs", response_model=list[JobRead])
def list_jobs(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> list[JobRead]:
    projects_service.get_project(db, owner_id=ctx.user.id, project_id=project_id)
    items = jobs_service.list_jobs(db, owner_id=ctx.user.id, project_id=project_id)
    return [JobRead.model_validate(j) for j in items]


@router.get("/projects/{project_id}/jobs/{job_id}", response_model=JobRead)
def get_job(
    project_id: uuid.UUID,
    job_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> JobRead:
    job = jobs_service.get_job(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        job_id=job_id,
    )
    return JobRead.model_validate(job)


@router.post("/projects/{project_id}/jobs/{job_id}/retry", response_model=JobRead)
def retry_job(
    project_id: uuid.UUID,
    job_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> JobRead:
    job = jobs_service.retry_failed_job(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        job_id=job_id,
    )
    return JobRead.model_validate(job)


@router.get(
    "/projects/{project_id}/findings",
    response_model=PaginatedResponse[FindingRead],
)
def list_findings(
    project_id: uuid.UUID,
    request_id: uuid.UUID | None = Query(default=None),
    include_rejected: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FindingRead]:
    """List validated findings. Rejected items are hidden unless include_rejected=true."""
    projects_service.get_project(db, owner_id=ctx.user.id, project_id=project_id)
    items, total = pipeline_repo.list_findings_for_project(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        request_id=request_id,
        include_rejected=include_rejected,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[FindingRead.model_validate(f) for f in items],
        page=PageMeta(total=total, limit=limit, offset=offset),
    )


@router.post(
    "/projects/{project_id}/findings",
    response_model=FindingRead,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_finding(
    project_id: uuid.UUID,
    payload: FindingManualCreate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> FindingRead:
    """Add a finding manually (labelled user-added, still quote-validated)."""
    finding = findings_service.create_manual_finding(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        request_id=payload.request_id,
        kind=payload.kind,
        certainty=payload.certainty,
        statement=payload.statement,
        quote=payload.quote,
    )
    return FindingRead.model_validate(finding)


@router.patch(
    "/projects/{project_id}/findings/{finding_id}",
    response_model=FindingRead,
)
def review_finding(
    project_id: uuid.UUID,
    finding_id: uuid.UUID,
    payload: FindingReviewUpdate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> FindingRead:
    """Confirm, edit, reclassify, or reject a finding with optimistic locking."""
    finding = findings_service.review_finding(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        finding_id=finding_id,
        action=payload.action,
        expected_version=payload.version,
        statement=payload.statement,
        kind=payload.kind,
        certainty=payload.certainty,
    )
    return FindingRead.model_validate(finding)
