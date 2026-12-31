"""Authentication, session lifecycle, CSRF derivation, and login rate limiting."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.base import utcnow
from app.errors import (
    ConflictError,
    InvalidCredentialsError,
    RateLimitError,
    ValidationAppError,
)
from app.models.entities import User, UserSession
from app.repositories import sessions as sessions_repo
from app.repositories import users as users_repo
from app.security import (
    derive_csrf_token,
    generate_session_token,
    hash_password,
    hash_session_token,
    hmac_key_hash,
    needs_password_rehash,
    verify_csrf_token,
    verify_password,
)
from app.services import audit as audit_service


@dataclass(frozen=True)
class AuthenticatedContext:
    user: User
    session: UserSession
    csrf_token: str


def _validate_password_policy(password: str) -> None:
    if len(password) < 12:
        raise ValidationAppError("Password must be at least 12 characters long.")
    if len(password) > 128:
        raise ValidationAppError("Password must be at most 128 characters long.")


def _issue_session(
    db: Session,
    *,
    user: User,
    settings: Settings,
) -> tuple[str, AuthenticatedContext]:
    now = utcnow()
    raw_token = generate_session_token()
    token_hash = hash_session_token(raw_token)
    expires_at = now + timedelta(hours=settings.session_ttl_hours)
    session = sessions_repo.create_session(
        db,
        user_id=user.id,
        token_hash=token_hash,
        expires_at=expires_at,
        now=now,
    )
    csrf_token = derive_csrf_token(settings.secret_key, token_hash)
    return raw_token, AuthenticatedContext(user=user, session=session, csrf_token=csrf_token)


def register_user(
    db: Session,
    *,
    email: str,
    password: str,
    settings: Settings,
    display_name: str | None = None,
) -> tuple[str, AuthenticatedContext]:
    """Create a user account and start a server-side session."""
    _validate_password_policy(password)
    normalized_email = email.strip().lower()
    if users_repo.get_by_email(db, normalized_email) is not None:
        raise ConflictError("An account with this email already exists.", code="email_exists")

    password_hash = hash_password(password)
    try:
        user = users_repo.create(
            db,
            email=normalized_email,
            password_hash=password_hash,
            daily_ai_limit=settings.ai_daily_call_limit_per_user,
        )
        raw_token, ctx = _issue_session(db, user=user, settings=settings)
        audit_service.record_event(
            db,
            owner_id=user.id,
            entity_type="user",
            entity_id=user.id,
            action="registered",
            metadata={"display_name": display_name} if display_name else None,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "An account with this email already exists.", code="email_exists"
        ) from exc
    return raw_token, ctx


def login_user(
    db: Session,
    *,
    email: str,
    password: str,
    client_ip: str,
    settings: Settings,
) -> tuple[str, AuthenticatedContext]:
    """Authenticate a user with login rate limiting and Argon2 verification."""
    now = utcnow()
    email_hash = hmac_key_hash(settings.secret_key, "email", email)
    ip_hash = hmac_key_hash(settings.secret_key, "ip", client_ip or "unknown")
    window_start = now - timedelta(minutes=settings.login_rate_limit_window_minutes)

    failed_count = sessions_repo.count_recent_failed_attempts(
        db,
        email_hash=email_hash,
        ip_hash=ip_hash,
        since=window_start,
    )
    if failed_count >= settings.login_rate_limit_max_attempts:
        raise RateLimitError(
            f"Too many failed login attempts. Try again in "
            f"{settings.login_rate_limit_window_minutes} minutes."
        )

    user = users_repo.get_by_email(db, email)
    if user is None or not verify_password(user.password_hash, password):
        sessions_repo.record_login_attempt(
            db,
            email_hash=email_hash,
            ip_hash=ip_hash,
            succeeded=False,
            now=now,
        )
        db.commit()
        raise InvalidCredentialsError()

    if needs_password_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    sessions_repo.record_login_attempt(
        db,
        email_hash=email_hash,
        ip_hash=ip_hash,
        succeeded=True,
        now=now,
    )
    raw_token, ctx = _issue_session(db, user=user, settings=settings)
    audit_service.record_event(
        db,
        owner_id=user.id,
        entity_type="session",
        entity_id=ctx.session.id,
        action="logged_in",
    )
    db.commit()
    return raw_token, ctx


def get_authenticated_context(
    db: Session,
    *,
    raw_token: str | None,
    settings: Settings,
) -> AuthenticatedContext | None:
    """Resolve an active server-side session from the raw cookie value."""
    if not raw_token:
        return None
    now = utcnow()
    token_hash = hash_session_token(raw_token)
    session = sessions_repo.get_active_by_token_hash(db, token_hash=token_hash, now=now)
    if session is None:
        return None
    user = users_repo.get_by_id(db, session.user_id)
    if user is None:
        return None
    session.last_seen_at = now
    db.commit()
    csrf_token = derive_csrf_token(settings.secret_key, token_hash)
    return AuthenticatedContext(user=user, session=session, csrf_token=csrf_token)


def check_csrf(ctx: AuthenticatedContext, candidate: str | None, settings: Settings) -> bool:
    """Verify a CSRF token matches the authenticated session."""
    if not candidate:
        return False
    return verify_csrf_token(settings.secret_key, ctx.session.token_hash, candidate)


def logout_session(db: Session, *, ctx: AuthenticatedContext) -> None:
    """Revoke the current server-side session."""
    sessions_repo.revoke_session(db, ctx.session, now=utcnow())
    audit_service.record_event(
        db,
        owner_id=ctx.user.id,
        entity_type="session",
        entity_id=ctx.session.id,
        action="logged_out",
    )
    db.commit()


def delete_account(db: Session, *, user_id: uuid.UUID) -> bool:
    """Hard-delete a user account and cascade-delete all owned data."""
    deleted = users_repo.delete_user(db, user_id)
    db.commit()
    return deleted
