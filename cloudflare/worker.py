"""Non-destructive Cloudflare Python Worker ASGI adapter for ScopePilot.

Wraps the existing FastAPI application (``app.main:app``) so 100% of ScopePilot's
Python business logic (services, CDD, dependencies, quote validation, scope diffs,
AI prompts, schemas, and API routes) remains untouched and in full parity with
Mrunal's Python branch.

Nothing in ``app/`` is rewritten or replaced. Local development continues to run
``uvicorn app.main:app`` identically.

Runtime notes for Cloudflare Python Workers (Pyodide):
- ``DB`` binding is a Cloudflare D1 database (schema in ``cloudflare/d1/schema.sql``).
- ``SECRET_KEY`` and ``GEMINI_API_KEY`` are injected via ``wrangler secret put``.
- If ``sqlalchemy-cloudflare-d1`` is installed in the Worker bundle, register it
  before creating the SQLAlchemy engine; otherwise bind via the D1 REST/binding URL.
"""

from __future__ import annotations

import os
from typing import Any

# Mirror Cloudflare Worker env vars into os.environ before importing app settings.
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
        # Leave default engine configuration intact outside Pyodide/D1 environments.
        pass


def _build_app(env: Any = None) -> Any:
    _sync_env(env)
    _bind_d1_if_available(env)
    from app.main import app as fastapi_app

    return fastapi_app


# Default entrypoint for Cloudflare Python Workers runtime (`workers.asgi`).
# Import FastAPI + SQLAlchemy ONCE at module top level so Cloudflare snapshots
# the initialized modules during deploy instead of inside the 10 ms Free request budget.
try:
    from workers import WorkerEntrypoint, asgi  # type: ignore[import-not-found]

    _SNAPSHOT_APP = _build_app()

    class Default(WorkerEntrypoint):  # type: ignore[misc]
        async def fetch(self, request: Any) -> Any:
            try:
                _sync_env(self.env)
                _bind_d1_if_available(self.env)
                return await asgi.fetch(_SNAPSHOT_APP, request, self.env)
            except Exception as exc:
                import json
                import traceback
                from workers import Response  # type: ignore[import-not-found]

                payload = {
                    "error": type(exc).__name__,
                    "message": str(exc),
                    "traceback": traceback.format_exc()[-1500:],
                }
                return Response(
                    json.dumps(payload),
                    status=500,
                    headers={"content-type": "application/json"},
                )

except ImportError:
    # Allows importing/linting this module cleanly in standard local Python too.
    app = _build_app()
