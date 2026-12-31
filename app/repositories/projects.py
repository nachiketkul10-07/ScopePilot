"""Owner-scoped project repository."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import Project


def list_for_owner(
    db: Session,
    *,
    owner_id: uuid.UUID,
    limit: int,
    offset: int,
) -> tuple[list[Project], int]:
    total_stmt = select(func.count(Project.id)).where(Project.owner_id == owner_id)
    total = int(db.execute(total_stmt).scalar_one())
    items_stmt = (
        select(Project)
        .where(Project.owner_id == owner_id)
        .order_by(Project.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    items = list(db.execute(items_stmt).scalars().all())
    return items, total


def get_for_owner(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> Project | None:
    stmt = select(Project).where(Project.id == project_id, Project.owner_id == owner_id)
    return db.execute(stmt).scalar_one_or_none()


def create(
    db: Session,
    *,
    owner_id: uuid.UUID,
    title: str,
    profile_key: str | None,
) -> Project:
    project = Project(owner_id=owner_id, title=title.strip(), profile_key=profile_key)
    db.add(project)
    db.flush()
    return project


def delete(db: Session, project: Project) -> None:
    db.delete(project)
    db.flush()
