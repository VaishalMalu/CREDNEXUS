"""Async SQLAlchemy engine and session management for Supabase PostgreSQL & test SQLite."""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from crednexus.shared.config import get_settings


class Base(DeclarativeBase):
    """Base declarative class for all CredNexus ORM models."""


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        db_url = settings.database_url
        if db_url.startswith("postgres://"):
            db_url = "postgresql+asyncpg://" + db_url.removeprefix("postgres://")
        elif db_url.startswith("postgresql://"):
            db_url = "postgresql+asyncpg://" + db_url.removeprefix("postgresql://")
        is_sqlite = db_url.startswith("sqlite")
        kwargs: dict = {"echo": False}
        if not is_sqlite:
            kwargs.update(
                {
                    "pool_pre_ping": True,
                    "pool_size": 10,
                    "max_overflow": 20,
                }
            )
            if db_url.startswith("postgresql+asyncpg") and (
                ":6543" in db_url or "pooler.supabase.com" in db_url
            ):
                kwargs["connect_args"] = {"statement_cache_size": 0}
        _engine = create_async_engine(db_url, **kwargs)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    factory = get_session_factory()
    async with factory() as session:
        yield session


def reset_engine() -> None:
    """Reset cached engine (used in tests when switching DATABASE_URL)."""
    global _engine, _session_factory
    _engine = None
    _session_factory = None
