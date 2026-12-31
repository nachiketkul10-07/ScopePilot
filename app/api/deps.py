"""Shared workspace authentication dependencies."""

from __future__ import annotations

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.session import get_db
from app.errors import AuthenticationError
from app.services import auth
from app.services.workspace import WorkspaceContext

bearer = HTTPBearer(auto_error=False)


def require_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> auth.AuthenticatedContext:
    ctx = auth.get_authenticated_context(
        db, raw_token=credentials.credentials if credentials else None, settings=settings
    )
    if ctx is None:
        raise AuthenticationError()
    return ctx


def require_workspace(
    ctx: auth.AuthenticatedContext = Depends(require_session),
) -> WorkspaceContext:
    return WorkspaceContext(user=ctx.user)
