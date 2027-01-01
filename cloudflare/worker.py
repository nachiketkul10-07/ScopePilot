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


_DIAG: dict[str, Any] = {}


def _bind_d1_if_available(env: Any) -> None:
    """Attach the native D1 binding when running inside Cloudflare Workers."""
    db_binding = getattr(env, "DB", None) if env is not None else None
    _DIAG["has_db_binding"] = db_binding is not None
    if db_binding is None:
        return
    try:
        import app.db.session as db_session  # noqa: WPS433

        if db_session.has_override_engine():
            _DIAG["has_override_engine"] = True
            return
        from sqlalchemy_cloudflare_d1 import create_engine_from_binding  # type: ignore[import-not-found]

        engine = create_engine_from_binding(db_binding)
        db_session.set_override_engine(engine)
        _DIAG["d1_import_ok"] = True
        _DIAG["has_override_engine"] = True
    except Exception as exc:
        _DIAG["d1_import_ok"] = False
        _DIAG["d1_error"] = f"{type(exc).__name__}: {exc}"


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
                if "/api/v1/worker-diag" in str(getattr(request, "url", "")):
                    import json
                    from workers import Response  # type: ignore[import-not-found]

                    import app.db.session as db_session

                    diag = {
                        **_DIAG,
                        "override_active": db_session.has_override_engine(),
                        "db_url": os.environ.get("DATABASE_URL", ""),
                        "gemini_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
                    }
                    try:
                        from sqlalchemy import text

                        with db_session.get_engine().connect() as conn:
                            count = conn.execute(
                                text("SELECT COUNT(*) FROM sqlite_master WHERE type='table'")
                            ).scalar()
                        diag["d1_table_count"] = count
                    except Exception as exc:
                        diag["d1_query_error"] = f"{type(exc).__name__}: {exc}"
                    if "demo=1" in str(getattr(request, "url", "")):
                        try:
                            import traceback

                            from app.api.v1.auth import demo as demo_endpoint
                            from app.config import get_settings

                            with db_session.get_sessionmaker()() as s:
                                out = demo_endpoint(db=s, settings=get_settings())
                            diag["demo_ok"] = True
                            diag["demo_keys"] = sorted(out.keys()) if isinstance(out, dict) else type(out).__name__
                        except Exception as exc:
                            import traceback

                            diag["demo_ok"] = False
                            diag["demo_error"] = f"{type(exc).__name__}: {exc}"
                            diag["demo_tb"] = traceback.format_exc()[-1000:]
                    return Response(
                        json.dumps(diag),
                        status=200,
                        headers={"content-type": "application/json"},
                    )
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
