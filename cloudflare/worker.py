"""Non-destructive Cloudflare Python Worker ASGI adapter for ScopePilot.

Wraps the existing FastAPI application (``app.main:app``) so 100% of ScopePilot's
Python business logic remains untouched. Local development continues to run
``uvicorn app.main:app`` identically.
"""

from __future__ import annotations

import os
from typing import Any

_ENV_KEYS = (
    "ENVIRONMENT",
    "DATABASE_URL",
    "SECRET_KEY",
    "ALLOWED_ORIGINS",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_CRITIC_MODEL",
)


def _sync_env(env: Any) -> None:
    if env is None:
        return
    changed = False
    for key in _ENV_KEYS:
        value = getattr(env, key, None)
        if value is not None and str(value) != "":
            sval = str(value)
            if os.environ.get(key) != sval:
                os.environ[key] = sval
                changed = True
    if changed:
        try:
            from app.config import get_settings

            get_settings.cache_clear()
        except ImportError:
            pass


def _bind_d1_if_available(env: Any) -> None:
    """Attach the native D1 binding when running inside Cloudflare Workers."""
    db_binding = getattr(env, "DB", None) if env is not None else None
    if db_binding is None:
        return
    try:
        import app.db.session as db_session  # noqa: WPS433

        if db_session.has_override_engine():
            return
        from sqlalchemy_cloudflare_d1 import create_engine_from_binding  # type: ignore[import-not-found]

        engine = create_engine_from_binding(db_binding)
        db_session.set_override_engine(engine)
    except ImportError:
        pass


def _build_app(env: Any = None) -> Any:
    _sync_env(env)
    _bind_d1_if_available(env)
    from app.main import app as fastapi_app

    return fastapi_app


# Import FastAPI + SQLAlchemy ONCE at module top level so Cloudflare snapshots them.
try:
    from workers import WorkerEntrypoint, asgi  # type: ignore[import-not-found]

    _SNAPSHOT_APP = _build_app()

    class Default(WorkerEntrypoint):  # type: ignore[misc]
        async def fetch(self, request: Any) -> Any:
            _sync_env(self.env)
            _bind_d1_if_available(self.env)
            return await asgi.fetch(_SNAPSHOT_APP, request, self.env)

except ImportError:
    app = _build_app()
