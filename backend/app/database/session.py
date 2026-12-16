"""Async SQLAlchemy engine and session factory.

Sessions do NOT auto-commit. Services call `await session.commit()` explicitly so
that transaction boundaries are visible in the code.
"""

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


def _create_engine() -> AsyncEngine:
    settings = get_settings()
    options: dict[str, Any] = {
        "pool_pre_ping": True,
        "connect_args": {"timeout": 5},  # asyncpg connect timeout, seconds
    }
    if settings.is_test:
        # Each test may run on its own event loop; pooled connections cannot cross loops.
        options["poolclass"] = NullPool
    else:
        options.update(pool_size=10, max_overflow=10, pool_recycle=1800)
    return create_async_engine(settings.database_url, **options)


engine: AsyncEngine = _create_engine()

AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding one session per request."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def dispose_engine() -> None:
    await engine.dispose()