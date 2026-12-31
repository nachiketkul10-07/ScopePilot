"""Owner-scoped project service."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.errors import ConflictError, NotFoundError, ValidationAppError
from app.models.entities import VALID_PROFILE_KEYS, Project
from app.repositories import projects as projects_repo
from app.services import audit as audit_service


def _normalize_profile_key(profile_key: str | None) -> str | None:
    if profile_key is None or profile_key.strip() == "":
        return None
    cleaned = profile_key.strip().lower()
    if cleaned not in VALID_PROFILE_KEYS:
        allowed = ", ".join(VALID_PROFILE_KEYS)
        raise ValidationAppError(f"Profile must be one of: {allowed}.")
    return cleaned


def list_projects(
    db: Session,
    *,
    owner_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Project], int]:
    return projects_repo.list_for_owner(db, owner_id=owner_id, limit=limit, offset=offset)


def get_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> Project:
    project = projects_repo.get_for_owner(db, owner_id=owner_id, project_id=project_id)
    if project is None:
        raise NotFoundError("Project")
    return project


def create_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    title: str,
    profile_key: str | None = None,
) -> Project:
    cleaned_title = title.strip()
    if not cleaned_title:
        raise ValidationAppError("Project title cannot be empty.")
    if len(cleaned_title) > 200:
        raise ValidationAppError("Project title must be 200 characters or fewer.")
    normalized_profile = _normalize_profile_key(profile_key)
    project = projects_repo.create(
        db,
        owner_id=owner_id,
        title=cleaned_title,
        profile_key=normalized_profile,
    )
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project.id,
        entity_type="project",
        entity_id=project.id,
        action="created",
        metadata={"profile_key": normalized_profile},
    )
    db.commit()
    db.refresh(project)
    return project


def update_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    expected_version: int,
    title: str | None = None,
    profile_key: str | None = None,
    update_profile: bool = False,
) -> Project:
    project = get_project(db, owner_id=owner_id, project_id=project_id)
    if project.version != expected_version:
        raise ConflictError(
            "This project was modified elsewhere. Refresh and try again.",
            code="version_conflict",
        )
    if title is not None:
        cleaned_title = title.strip()
        if not cleaned_title:
            raise ValidationAppError("Project title cannot be empty.")
        project.title = cleaned_title
    if update_profile:
        project.profile_key = _normalize_profile_key(profile_key)
    project.version += 1
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project.id,
        entity_type="project",
        entity_id=project.id,
        action="updated",
        metadata={"version": project.version},
    )
    db.commit()
    db.refresh(project)
    return project


def delete_project(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> None:
    project = get_project(db, owner_id=owner_id, project_id=project_id)
    projects_repo.delete(db, project)
    audit_service.record_event(
        db,
        owner_id=owner_id,
        entity_type="project",
        entity_id=project_id,
        action="deleted",
    )
    db.commit()
