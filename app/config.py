"""Application configuration loaded strictly from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed environment settings shared by web, API, and worker processes."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    email_mode: Literal["off", "local", "resend"] = "off"
    email_preview_dir: str = ""
    resend_api_key: str = Field(default="", repr=False)
    mail_from: str = ""

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "ScopePilot"
    log_level: str = "INFO"
    allowed_origins: str = (
        "https://scopepilot-8ev.pages.dev,https://scopepilot.pages.dev,"
        "http://localhost:8000,http://127.0.0.1:8000,http://localhost:5173,http://127.0.0.1:5173"
    )

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://briefready:briefready@localhost:5432/briefready"
    )

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        # Neon / Render provide postgresql:// or postgres:// URLs; SQLAlchemy 2 uses psycopg v3.
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://") :]
        if value.startswith("postgresql://") and "+psycopg" not in value:
            return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    # Security & sessions
    secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-production-32bytes",
        min_length=32,
    )
    session_cookie_name: str = "briefready_session"
    session_ttl_hours: int = Field(default=168, ge=1, le=720)
    cookie_secure: bool = False
    login_rate_limit_max_attempts: int = Field(default=5, ge=1, le=100)
    login_rate_limit_window_minutes: int = Field(default=15, ge=1, le=1440)

    # AI limits & provider settings (Google Gemini — used starting Phase 2)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_critic_model: str = "gemini-3.5-flash-lite"
    gemini_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    gemini_max_output_tokens: int = Field(default=4096, ge=256, le=65536)
    gemini_timeout_seconds: float = Field(default=45.0, gt=1.0, le=300.0)
    website_research_timeout_seconds: float = Field(default=10.0, gt=1.0, le=60.0)
    website_research_cache_ttl_seconds: int = Field(default=86400, ge=0, le=604800)
    ai_daily_call_limit_per_user: int = Field(default=100, ge=1, le=10000)
    max_request_chars: int = Field(default=20000, ge=100, le=200000)

    # Worker settings (used starting Phase 2)
    job_poll_interval_seconds: float = Field(default=2.0, gt=0.1, le=60.0)
    job_lease_seconds: int = Field(default=120, ge=10, le=3600)
    job_max_attempts: int = Field(default=3, ge=1, le=10)

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        normalized = value.upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in allowed:
            msg = f"LOG_LEVEL must be one of {sorted(allowed)}"
            raise ValueError(msg)
        return normalized

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    settings = Settings()
    if settings.is_production and settings.secret_key.startswith("dev-only-"):
        msg = "SECRET_KEY must be set to a strong secret in production."
        raise RuntimeError(msg)
    if settings.is_production and not settings.cookie_secure:
        msg = "COOKIE_SECURE must be true in production."
        raise RuntimeError(msg)
    return settings
