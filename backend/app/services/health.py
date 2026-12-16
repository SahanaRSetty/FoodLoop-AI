"""Dependency health checks used by the readiness endpoint."""

import asyncio
import logging
import time

from sqlalchemy import text

from app.core.redis import create_redis_client
from app.database.session import engine
from app.schemas.health import ComponentHealth

logger = logging.getLogger(__name__)

CHECK_TIMEOUT_S = 5


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


async def check_postgres() -> ComponentHealth:
    started = time.perf_counter()
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_S):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
                server_version = (await conn.execute(text("SHOW server_version"))).scalar_one()
                pgvector_version = (
                    await conn.execute(
                        text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                    )
                ).scalar_one_or_none()
    except Exception as exc:
        # Full detail goes to server logs only. The response carries the class name.
        logger.warning("Postgres health check failed", exc_info=True)
        return ComponentHealth(
            name="postgres", status="error", latency_ms=_elapsed_ms(started), error=type(exc).__name__
        )

    if pgvector_version is None:
        return ComponentHealth(
            name="postgres",
            status="error",
            latency_ms=_elapsed_ms(started),
            detail={"server_version": str(server_version)},
            error="pgvector_extension_missing",
        )

    return ComponentHealth(
        name="postgres",
        status="ok",
        latency_ms=_elapsed_ms(started),
        detail={"server_version": str(server_version), "pgvector": str(pgvector_version)},
    )


async def check_redis() -> ComponentHealth:
    started = time.perf_counter()
    client = create_redis_client()
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_S):
            await client.ping()
            info = await client.info("server")
    except Exception as exc:
        logger.warning("Redis health check failed", exc_info=True)
        return ComponentHealth(
            name="redis", status="error", latency_ms=_elapsed_ms(started), error=type(exc).__name__
        )
    finally:
        await client.aclose()

    return ComponentHealth(
        name="redis",
        status="ok",
        latency_ms=_elapsed_ms(started),
        detail={"redis_version": str(info.get("redis_version", "unknown"))},
    )


async def check_all() -> list[ComponentHealth]:
    results = await asyncio.gather(check_postgres(), check_redis())
    return list(results)