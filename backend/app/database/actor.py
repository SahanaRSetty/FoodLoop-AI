"""Transaction-local database actor attribution helper.

PostgreSQL triggers on donations, transport_assignments, distribution_verifications,
and ngo_verifications require an identified actor in transaction-local GUCs:
  - app.actor_type
  - app.actor_user_id
  - app.actor_ref
  - app.actor_reason
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.database.models.constants import ACTOR_TYPES


async def set_db_actor(
    db: AsyncSession | AsyncConnection,
    *,
    actor_type: str,
    actor_user_id: uuid.UUID | str | None = None,
    actor_ref: str | None = None,
    reason: str | None = None,
) -> None:
    """Set transaction-local actor context for PostgreSQL audit/history triggers.

    Uses `set_config(..., is_local => true)` so settings apply only to the
    current transaction and never leak across pooled connections.
    """
    if actor_type not in ACTOR_TYPES:
        raise ValueError(
            f"Invalid actor_type {actor_type!r}. Must be one of {sorted(ACTOR_TYPES)}."
        )

    user_id_str = str(actor_user_id) if actor_user_id is not None else ""
    ref_str = actor_ref.strip() if actor_ref else ""
    reason_str = reason.strip() if reason else ""

    if actor_type == "user" and not user_id_str:
        raise ValueError("actor_user_id is required when actor_type='user'.")
    if not user_id_str and not ref_str:
        raise ValueError("Either actor_user_id or actor_ref must be provided.")

    params: dict[str, Any] = {
        "actor_type": actor_type,
        "actor_user_id": user_id_str,
        "actor_ref": ref_str,
        "actor_reason": reason_str,
    }
    await db.execute(
        text(
            "SELECT "
            "set_config('app.actor_type', :actor_type, true), "
            "set_config('app.actor_user_id', :actor_user_id, true), "
            "set_config('app.actor_ref', :actor_ref, true), "
            "set_config('app.actor_reason', :actor_reason, true)"
        ),
        params,
    )
