"""FastAPI application factory serving the API and built React SPA on a single port."""

from __future__ import annotations

import html
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.health import router as health_router
from app.api.v1.audit import router as api_audit_router
from app.api.v1.auth import router as api_auth_router
from app.api.v1.cdd import router as api_cdd_router
from app.api.v1.changes import router as api_changes_router
from app.api.v1.expectation_match import router as api_expectation_match_router
from app.api.v1.frontend_adapter import router as api_frontend_adapter_router
from app.api.v1.pipeline import router as api_pipeline_router
from app.api.v1.projects import router as api_projects_router
from app.api.v1.scope import router as api_scope_router
from app.config import get_settings
from app.errors import AppError
from app.logging import configure_logging, request_id_ctx
from app.schemas.common import ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)

FRONTEND_DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"


def _is_api_path(path: str) -> bool:
    return path.startswith("/api/") or path in {"/health", "/ready"}


def _error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, object] | None = None,
) -> Response:
    req_id = request_id_ctx.get()
    if _is_api_path(request.url.path):
        body = ErrorResponse(
            error=ErrorDetail(
                code=code,
                message=message,
                details=details or {},
                request_id=req_id,
            )
        )
        return JSONResponse(status_code=status_code, content=body.model_dump())

    escaped_msg = html.escape(message)
    escaped_req_id = html.escape(req_id)
    return HTMLResponse(
        content=(
            "<!doctype html><html><head><title>ScopePilot Error</title></head>"
            f"<body><h1>Error {status_code}</h1><p>{escaped_msg}</p>"
            f"<small>Request ID: {escaped_req_id}</small></body></html>"
        ),
        status_code=status_code,
    )


def _resolve_spa_file(dist_root: Path, rel_path: str) -> Path | None:
    if not rel_path or rel_path.startswith("/"):
        return None
    root_resolved = dist_root.resolve()
    candidate = (root_resolved / rel_path).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        return None
    if candidate.is_file():
        return candidate
    return None


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "Turn informal client requests into traceable requirements, "
            "explicit decisions, and an approved, versioned scope."
        ),
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_and_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        raw_id = request.headers.get("X-Request-ID")
        req_id = raw_id[:64] if raw_id else str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "Unhandled exception during request",
                extra={"method": request.method, "path": request.url.path},
            )
            response = _error_response(
                request,
                status_code=500,
                code="internal_error",
                message="An unexpected error occurred.",
            )
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
        if not request.url.path.startswith("/api/docs") and not request.url.path.startswith(
            "/api/redoc"
        ):
            if _is_api_path(request.url.path):
                response.headers["Content-Security-Policy"] = (
                    "default-src 'none'; script-src 'none'; "
                    "frame-ancestors 'none'; base-uri 'none'"
                )
            else:
                response.headers["Content-Security-Policy"] = (
                    "default-src 'self'; "
                    "script-src 'self' 'unsafe-eval'; "
                    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                    "font-src 'self' https://fonts.gstatic.com data:; "
                    "img-src 'self' data: blob:; "
                    "connect-src 'self'; "
                    "worker-src 'self' blob:; "
                    "frame-ancestors 'none'; base-uri 'self'"
                )
        if settings.cookie_secure or settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        logger.info(
            "http_request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
                "request_id": req_id,
            },
        )
        return response

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> Response:
        return _error_response(
            request,
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> Response:
        safe_errors = [
            {"loc": list(err["loc"]), "msg": err["msg"], "type": err["type"]}
            for err in exc.errors()
        ]
        return _error_response(
            request,
            status_code=422,
            code="validation_error",
            message="Invalid request input.",
            details={"errors": safe_errors},
        )

    app.include_router(health_router)
    app.include_router(api_audit_router, prefix="/api/v1")
    app.include_router(api_auth_router, prefix="/api/v1")
    app.include_router(api_frontend_adapter_router, prefix="/api/v1")
    app.include_router(api_projects_router, prefix="/api/v1")
    app.include_router(api_pipeline_router, prefix="/api/v1")
    app.include_router(api_cdd_router, prefix="/api/v1")
    app.include_router(api_changes_router, prefix="/api/v1")
    app.include_router(api_expectation_match_router, prefix="/api/v1")
    app.include_router(api_scope_router, prefix="/api/v1")

    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(request: Request, full_path: str) -> Response:
        if _is_api_path(request.url.path) or request.url.path == "/api":
            return _error_response(
                request,
                status_code=404,
                code="not_found",
                message="API endpoint not found.",
            )

        index_file = FRONTEND_DIST_DIR / "index.html"
        if not index_file.is_file():
            return HTMLResponse(
                content=(
                    "<!doctype html><html><head><title>ScopePilot</title></head>"
                    "<body style='font-family:sans-serif;padding:2rem'>"
                    "<h1>Frontend build not found</h1>"
                    "<p>Build the React frontend once, then reload:</p>"
                    "<pre>cd frontend\nnpm install\nnpm run build</pre>"
                    "</body></html>"
                ),
                status_code=503,
            )

        static_file = _resolve_spa_file(FRONTEND_DIST_DIR, full_path)
        if static_file is not None:
            return FileResponse(static_file)

        return FileResponse(index_file)

    return app


app = create_app()
