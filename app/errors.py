"""Domain exceptions mapped consistently across JSON API and HTML routes."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base application error carrying a safe external code and HTTP status."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "app_error",
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class AuthenticationError(AppError):
    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__(message, code="authentication_required", status_code=401)


class InvalidCredentialsError(AppError):
    def __init__(self) -> None:
        super().__init__(
            "Invalid email or password.",
            code="invalid_credentials",
            status_code=401,
        )


class CSRFError(AppError):
    def __init__(self, message: str = "Invalid or missing CSRF token.") -> None:
        super().__init__(message, code="csrf_invalid", status_code=403)


class RateLimitError(AppError):
    def __init__(
        self,
        message: str = "Too many attempts. Please try again later.",
    ) -> None:
        super().__init__(message, code="rate_limited", status_code=429)


class NotFoundError(AppError):
    def __init__(self, entity: str = "Resource") -> None:
        super().__init__(f"{entity} not found.", code="not_found", status_code=404)


class ConflictError(AppError):
    def __init__(self, message: str, *, code: str = "conflict") -> None:
        super().__init__(message, code=code, status_code=409)


class ValidationAppError(AppError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="validation_error",
            status_code=422,
            details=details,
        )
