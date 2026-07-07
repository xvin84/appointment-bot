"""Async engine and session factory. Creates tables on startup for SQLite."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from core.config import get_settings
from db.models import Base

_settings = get_settings()

engine = create_async_engine(_settings.db_url, future=True)
async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def init_db() -> None:
    """Create tables if they do not exist. Fine for SQLite / small deployments;
    swap for Alembic migrations once the schema needs to evolve in production."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
