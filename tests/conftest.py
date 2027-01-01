"""Shared pytest fixtures.

When TEST_DATABASE_URL is set (e.g. PostgreSQL in CI), tests run against that database.
Otherwise they run against an isolated temporary SQLite database with foreign keys enabled
so unit and integration tests can execute locally without Docker.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.db.base import Base
from app.db.session import build_engine, get_db
from app.main import create_app


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        secret_key="test-only-secret-key-at-least-thirty-two-characters-long",
        cookie_secure=False,
        gemini_api_key="",
        login_rate_limit_max_attempts=3,
        login_rate_limit_window_minutes=15,
    )


@pytest.fixture()
def db_engine(tmp_path: Path) -> Generator[Engine, None, None]:
    env_url = os.environ.get("TEST_DATABASE_URL")
    url = env_url if env_url else f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    engine = build_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    db_engine: Engine,
    test_settings: Settings,
) -> Generator[TestClient, None, None]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)

    def _override_db() -> Generator[Session, None, None]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    def _override_settings() -> Settings:
        return test_settings

    app = create_app()
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    with TestClient(app) as test_client:
        demo = test_client.post("/api/v1/auth/demo")
        assert demo.status_code == 200
        test_client.headers["Authorization"] = f"Bearer {demo.json()['access_token']}"
        yield test_client
