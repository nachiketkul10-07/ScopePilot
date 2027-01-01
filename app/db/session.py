"""SQLAlchemy engine and session management."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy 2 engine tuned for PostgreSQL (with FK pragma on SQLite tests)."""
    connect_args: dict[str, Any] = {}
    kwargs: dict[str, Any] = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    else:
        kwargs["pool_size"] = 5
        kwargs["max_overflow"] = 10

    engine = create_engine(database_url, connect_args=connect_args, **kwargs)

    if database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn: Any, _connection_record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


_override_engine: Engine | None = None


def set_override_engine(engine: Engine) -> None:
    """Inject a runtime-specific engine (e.g., Cloudflare D1 binding inside Workers)."""
    global _override_engine
    _override_engine = engine
    get_sessionmaker.cache_clear()


def has_override_engine() -> bool:
    return _override_engine is not None


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return cached process-wide engine (or Worker-injected override engine)."""
    if _override_engine is not None:
        return _override_engine
    return build_engine(get_settings().database_url)


@lru_cache(maxsize=1)
def get_sessionmaker() -> sessionmaker[Session]:
    """Return cached sessionmaker bound to process-wide engine."""
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()
