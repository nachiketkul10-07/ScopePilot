"""Session and login-attempt repository."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import LoginAttempt, UserSession


def create_session(
    db: Session,
    *,
    user_id: uuid.UUID,
    token_hash: str,
    expires_at: datetime,
    now: datetime,
) -> UserSession:
    session = UserSession(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
        created_at=now,
        last_seen_at=now,
    )
    db.add(session)
    db.flush()
    return session


def get_active_by_token_hash(
    db: Session,
    *,
    token_hash: str,
    now: datetime,
) -> UserSession | None:
    stmt = select(UserSession).options(joinedload(UserSession.user)).where(
        and_(
            UserSession.token_hash == token_hash,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )
    return db.execute(stmt).scalar_one_or_none()


def revoke_session(db: Session, session: UserSession, *, now: datetime) -> None:
    session.revoked_at = now
    db.flush()


def record_login_attempt(
    db: Session,
    *,
    email_hash: str,
    ip_hash: str,
    succeeded: bool,
    now: datetime,
) -> None:
    db.add(
        LoginAttempt(
            email_hash=email_hash,
            ip_hash=ip_hash,
            succeeded=succeeded,
            created_at=now,
        )
    )
    db.flush()


def count_recent_failed_attempts(
    db: Session,
    *,
    email_hash: str,
    ip_hash: str,
    since: datetime,
) -> int:
    stmt = select(func.count(LoginAttempt.id)).where(
        and_(
            LoginAttempt.succeeded.is_(False),
            LoginAttempt.created_at >= since,
            or_(
                LoginAttempt.email_hash == email_hash,
                LoginAttempt.ip_hash == ip_hash,
            ),
        )
    )
    return int(db.execute(stmt).scalar_one())
