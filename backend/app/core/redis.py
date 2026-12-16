"""Redis client factory.

A new short-lived client is created per call. That is loop-safe and sufficient for
health checks. A shared client for pub/sub (WebSocket fan-out) is added in Phase 8.
"""

from redis.asyncio import Redis

from app.core.config import get_settings


def create_redis_client() -> Redis:
    settings = get_settings()
    return Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=3,
        socket_timeout=3,
        decode_responses=True,
    )