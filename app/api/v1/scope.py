"""JSON API endpoints for work items, dependency links, questions, brief, and baselines."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.api.deps import require_workspace
from app.db.session import get_db
from app.schemas.scope import (
    BaselineApproveRequest,
    BaselineDiffRead,
    BaselineRead,
    BriefDraftRead,
    BriefManualItemAdd,
    LinkSummaryRead,
    QuestionAnswerUpdate,
    QuestionRead,
    WorkItemCreate,
    WorkItemLinkCreate,
    WorkItemLinkReview,
    WorkItemStatusRead,
)
from app.services import baselines as baselines_service
from app.services import brief as brief_service
from app.services import dependencies as deps_service
from app.services import projects as projects_service
from app.services import questions as questions_service
from app.services.workspace import WorkspaceContext

router = APIRouter(tags=["scope"])


def _serialize_work_items(
    views: list[deps_service.ComputedWorkItemView],
) -> list[WorkItemStatusRead]:
    return [
        WorkItemStatusRead(
            id=v.id,
            title=v.title,
            description=v.description,
            is_user_added=v.is_user_added,
            computed_status=v.computed_status,
            explanation=v.explanation,
            blocking_decisions=v.blocking_decisions,
            links=[
                LinkSummaryRead(
                    id=lv.id,
                    decision_id=lv.decision_id,
                    decision_text=lv.decision_text,
                    decision_status=lv.decision_status,
                    link_basis=lv.link_basis,
                    review_status=lv.review_status,
                    version=lv.version,
                )
                for lv in v.links
            ],
            version=v.version,
        )
        for v in views
    ]


@router.get("/projects/{project_id}/work-items", response_model=list[WorkItemStatusRead])
def list_work_items(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> list[WorkItemStatusRead]:
    views = deps_service.list_work_items_with_status(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
    )
    return _serialize_work_items(views)


@router.post(
    "/projects/{project_id}/work-items",
    response_model=WorkItemStatusRead,
    status_code=status.HTTP_201_CREATED,
)
def create_work_item(
    project_id: uuid.UUID,
    payload: WorkItemCreate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> WorkItemStatusRead:
    item = deps_service.create_work_item(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        title=payload.title,
        description=payload.description,
        source_finding_id=payload.source_finding_id,
        is_user_added=True,
    )
    views = deps_service.list_work_items_with_status(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
    )
    matched = next(v for v in views if v.id == item.id)
    return _serialize_work_items([matched])[0]


@router.delete(
    "/projects/{project_id}/work-items/{work_item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_work_item(
    project_id: uuid.UUID,
    work_item_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    deps_service.delete_work_item(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        work_item_id=work_item_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/projects/{project_id}/links", status_code=status.HTTP_201_CREATED)
def create_link(
    project_id: uuid.UUID,
    payload: WorkItemLinkCreate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    link = deps_service.create_link(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        decision_id=payload.decision_id,
        work_item_id=payload.work_item_id,
        link_basis=payload.link_basis,
    )
    return {
        "id": str(link.id),
        "decision_id": str(link.decision_id),
        "work_item_id": str(link.work_item_id),
        "link_basis": link.link_basis,
        "review_status": link.review_status,
        "version": link.version,
    }


@router.patch("/projects/{project_id}/links/{link_id}")
def review_link(
    project_id: uuid.UUID,
    link_id: uuid.UUID,
    payload: WorkItemLinkReview,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    link = deps_service.review_link(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        link_id=link_id,
        review_status=payload.review_status,
        expected_version=payload.version,
    )
    return {
        "id": str(link.id),
        "review_status": link.review_status,
        "version": link.version,
    }


@router.post("/projects/{project_id}/questions/generate", response_model=list[QuestionRead])
def generate_questions(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> list[QuestionRead]:
    items = questions_service.generate_questions(db, owner_id=ctx.user.id, project_id=project_id)
    return [QuestionRead.model_validate(q) for q in items]


@router.get("/projects/{project_id}/questions", response_model=list[QuestionRead])
def list_questions(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> list[QuestionRead]:
    items = questions_service.list_questions(db, owner_id=ctx.user.id, project_id=project_id)
    return [QuestionRead.model_validate(q) for q in items]


@router.get("/projects/{project_id}/questions.md", response_class=PlainTextResponse)
def download_questions_md(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = projects_service.get_project(db, owner_id=ctx.user.id, project_id=project_id)
    items = questions_service.list_questions(db, owner_id=ctx.user.id, project_id=project_id)
    md = questions_service.render_questions_markdown(project.title, items)
    return PlainTextResponse(
        content=md,
        headers={"Content-Disposition": 'attachment; filename="questions.md"'},
    )


@router.patch("/projects/{project_id}/questions/{question_id}", response_model=QuestionRead)
def answer_question(
    project_id: uuid.UUID,
    question_id: uuid.UUID,
    payload: QuestionAnswerUpdate,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> QuestionRead:
    q = questions_service.answer_question(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        question_id=question_id,
        selected_answer=payload.selected_answer,
        answer_detail=payload.answer_detail,
        confirmed_by_human=payload.confirmed_by_human,
        expected_version=payload.version,
    )
    return QuestionRead.model_validate(q)


@router.post("/projects/{project_id}/brief/generate", response_model=BriefDraftRead)
def generate_brief(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> BriefDraftRead:
    draft = brief_service.generate_brief_draft(db, owner_id=ctx.user.id, project_id=project_id)
    return BriefDraftRead.model_validate(draft)


@router.get("/projects/{project_id}/brief", response_model=BriefDraftRead)
def get_brief(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> BriefDraftRead:
    draft = brief_service.get_brief_draft(db, owner_id=ctx.user.id, project_id=project_id)
    return BriefDraftRead.model_validate(draft)


@router.patch("/projects/{project_id}/brief", response_model=BriefDraftRead)
def add_brief_item(
    project_id: uuid.UUID,
    payload: BriefManualItemAdd,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> BriefDraftRead:
    draft = brief_service.add_manual_brief_item(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        target=payload.target,
        text=payload.text,
        section_heading=payload.section_heading,
        expected_version=payload.version,
    )
    return BriefDraftRead.model_validate(draft)


@router.get("/projects/{project_id}/brief.md", response_class=PlainTextResponse)
def download_brief_md(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    draft = brief_service.get_brief_draft(db, owner_id=ctx.user.id, project_id=project_id)
    return PlainTextResponse(
        content=draft.markdown_cache,
        headers={"Content-Disposition": 'attachment; filename="scope-brief.md"'},
    )


@router.post(
    "/projects/{project_id}/baselines/approve",
    response_model=BaselineRead,
    status_code=status.HTTP_201_CREATED,
)
def approve_baseline(
    project_id: uuid.UUID,
    payload: BaselineApproveRequest | None = None,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> BaselineRead:
    summary = payload.change_summary if payload is not None else None
    baseline = baselines_service.approve_baseline(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        change_summary=summary,
    )
    return BaselineRead.model_validate(baseline)


@router.get("/projects/{project_id}/baselines", response_model=list[BaselineRead])
def list_baselines(
    project_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> list[BaselineRead]:
    items = baselines_service.list_baselines(db, owner_id=ctx.user.id, project_id=project_id)
    return [BaselineRead.model_validate(b) for b in items]


@router.get(
    "/projects/{project_id}/baselines/{baseline_id}",
    response_model=BaselineRead,
)
def get_baseline(
    project_id: uuid.UUID,
    baseline_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> BaselineRead:
    baseline = baselines_service.get_baseline(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        baseline_id=baseline_id,
    )
    return BaselineRead.model_validate(baseline)


@router.get(
    "/projects/{project_id}/baselines/{baseline_id}/diff/{other_id}",
    response_model=BaselineDiffRead,
)
def diff_baselines(
    project_id: uuid.UUID,
    baseline_id: uuid.UUID,
    other_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> BaselineDiffRead:
    num_a, num_b, added, removed, unchanged = baselines_service.diff_baselines(
        db,
        owner_id=ctx.user.id,
        project_id=project_id,
        from_baseline_id=baseline_id,
        to_baseline_id=other_id,
    )
    return BaselineDiffRead(
        from_baseline=num_a,
        to_baseline=num_b,
        added=added,
        removed=removed,
        unchanged_count=unchanged,
    )
