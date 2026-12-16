"""Redis-backed idempotency helper for duplicate-safe workflow operations."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.core.redis import create_redis_client

logger = logging.getLogger(__name__)

_IDEMPOTENCY_PREFIX = "idempotency:"
_DEFAULT_TTL_S = 3600
_local_idempotency_cache: dict[str, str] = {}


async def get_idempotent_response(scope: str, key: str | None) -> dict[str, Any] | None:
    """Return a previously stored response payload for (scope, key), if any."""
    if not key:
        return None
    cache_key = f"{_IDEMPOTENCY_PREFIX}{scope}:{key.strip()}"
    if cache_key in _local_idempotency_cache:
        return json.loads(_local_idempotency_cache[cache_key])

    client = create_redis_client()
    try:
        raw = await client.get(cache_key)
        return json.loads(raw) if raw else None
    except Exception:
        logger.debug("Redis unavailable for idempotency lookup")
        return None
    finally:
        await client.aclose()


async def store_idempotent_response(
    scope: str,
    key: str | None,
    payload: dict[str, Any],
    *,
    ttl_seconds: int = _DEFAULT_TTL_S,
) -> None:
    """Persist an idempotent response payload in Redis (with process-local fallback)."""
    if not key:
        return
    cache_key = f"{_IDEMPOTENCY_PREFIX}{scope}:{key.strip()}"
    serialized = json.dumps(payload, default=str)
    _local_idempotency_cache[cache_key] = serialized

    client = create_redis_client()
    try:
        await client.setex(cache_key, ttl_seconds, serialized)
    except Exception:
        logger.debug("Redis unavailable for idempotency store")
    finally:
        await client.aclose()
