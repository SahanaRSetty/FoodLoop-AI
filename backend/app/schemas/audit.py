"""Audit event schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from app.schemas.common import ORMModel


class AuditEventResponse(ORMModel):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    action: str
    actor_type: str
    actor_user_id: uuid.UUID | None
    actor_ref: str | None
    reason: str | None
    before_state: dict | None
    after_state: dict | None
    created_at: datetime
