from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ScopePilot API"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"

    # Defaults to local SQLite file if DATABASE_URL is not provided so the app
    # runs out-of-the-box locally, while supporting PostgreSQL 16 via DATABASE_URL.
    database_url: str = "sqlite:///./scopepilot.db"

    jwt_secret: str = "scopepilot-local-dev-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 30

    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    llm_provider: str = "none"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""
    llm_timeout_seconds: int = 45

    max_request_chars: int = 20000
    demo_user_email: str = "demo@scopepilot.app"
    demo_user_name: str = "Atharva (Demo Lead)"
    demo_user_password: str = "scopepilot-demo-2026"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
