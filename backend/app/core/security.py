"""Password hashing (Argon2id), JWT creation/verification, and Redis token revocation."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import UnauthorizedError
from app.core.redis import create_redis_client

logger = logging.getLogger(__name__)

_password_hasher = PasswordHasher()
_REVOKED_KEY_PREFIX = "auth:revoked_jti:"
_USER_REVOKED_BEFORE_PREFIX = "auth:user_revoked_before:"
_local_revoked_jtis: set[str] = set()
_local_user_revoked_before: dict[str, int] = {}


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using Argon2."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain-text password against an Argon2 hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def create_access_token(
    subject: uuid.UUID | str,
    *,
    roles: list[str] | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, int]:
    """Create a signed JWT access token.

    Returns (encoded_jwt, jti, expires_in_seconds).
    """
    settings = get_settings()
    now = datetime.now(timezone.utc)
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + delta
    jti = str(uuid.uuid4())

    payload: dict[str, Any] = {
        "sub": str(subject),
        "jti": jti,
        "type": "access",
        "roles": sorted(set(roles or [])),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(
        payload,
        settings.secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return token, jti, int(delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "jti", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token has expired", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid access token", code="invalid_token") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Invalid token type", code="invalid_token")
    return payload


async def revoke_token_jti(jti: str, ttl_seconds: int) -> None:
    """Record a revoked token JTI in Redis (with local fallback if Redis is unavailable)."""
    _local_revoked_jtis.add(jti)
    if ttl_seconds <= 0:
        return
    client = create_redis_client()
    try:
        await client.setex(f"{_REVOKED_KEY_PREFIX}{jti}", ttl_seconds, "1")
    except Exception:
        logger.warning("Redis unavailable while revoking token jti; using process-local blocklist")
    finally:
        await client.aclose()


async def is_token_revoked(jti: str) -> bool:
    """Check whether a token JTI has been revoked."""
    if jti in _local_revoked_jtis:
        return True
    client = create_redis_client()
    try:
        val = await client.get(f"{_REVOKED_KEY_PREFIX}{jti}")
        return val is not None
    except Exception:
        return False
    finally:
        await client.aclose()


async def revoke_user_sessions(user_id: uuid.UUID, revoked_at_ts: int | None = None) -> None:
    """Revoke all access tokens issued at or before `revoked_at_ts` for a user."""
    settings = get_settings()
    cutoff = revoked_at_ts if revoked_at_ts is not None else int(datetime.now(timezone.utc).timestamp())
    uid_str = str(user_id)
    _local_user_revoked_before[uid_str] = max(cutoff, _local_user_revoked_before.get(uid_str, 0))
    ttl_seconds = max(60, settings.access_token_expire_minutes * 60)
    client = create_redis_client()
    try:
        await client.setex(f"{_USER_REVOKED_BEFORE_PREFIX}{uid_str}", ttl_seconds, str(cutoff))
    except Exception:
        logger.warning("Redis unavailable while revoking user sessions; using process-local cutoff")
    finally:
        await client.aclose()


async def is_user_session_revoked(user_id: uuid.UUID, token_iat: Any) -> bool:
    """Return True if the user's sessions were revoked at or after the token's `iat`."""
    if not isinstance(token_iat, (int, float)):
        return False
    iat_int = int(token_iat)
    uid_str = str(user_id)
    local_cutoff = _local_user_revoked_before.get(uid_str)
    if local_cutoff is not None and iat_int <= local_cutoff:
        return True
    client = create_redis_client()
    try:
        val = await client.get(f"{_USER_REVOKED_BEFORE_PREFIX}{uid_str}")
        if val is not None and iat_int <= int(val):
            return True
    except Exception:
        return False
    finally:
        await client.aclose()
    return False
