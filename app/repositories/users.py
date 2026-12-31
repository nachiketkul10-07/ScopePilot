"""User repository."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import User


def get_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    return db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()


def get_by_email(db: Session, email: str) -> User | None:
    normalized = email.strip().lower()
    return db.execute(select(User).where(User.email == normalized)).scalar_one_or_none()


def create(db: Session, *, email: str, password_hash: str, daily_ai_limit: int) -> User:
    user = User(
        email=email.strip().lower(),
        password_hash=password_hash,
        daily_ai_limit=daily_ai_limit,
    )
    db.add(user)
    db.flush()
    return user


def delete_user(db: Session, user_id: uuid.UUID) -> bool:
    user = get_by_id(db, user_id)
    if user is None:
        return False
    db.delete(user)
    db.flush()
    return True
