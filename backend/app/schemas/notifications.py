"""Pydantic schemas for in-app notifications and user notification preferences."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

NotificationCategory = Literal[
    "donations",
    "food_safety",
    "ngo_matching",
    "logistics",
    "verification",
    "ai_agents",
    "account",
]


class NotificationResponse(ORMModel):
    id: uuid.UUID
    recipient_user_id: uuid.UUID
    organisation_id: uuid.UUID | None
    notification_type: str
    category: NotificationCategory
    title: str
    message: str
    related_entity_type: str | None
    related_entity_id: uuid.UUID | None
    action_url: str | None
    metadata: dict[str, Any] | None = Field(default=None, validation_alias="metadata_json")
    is_read: bool
    read_at: datetime | None
    email_sent: bool
    email_sent_at: datetime | None
    created_at: datetime
    updated_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int
    limit: int
    offset: int


class UnreadCountResponse(BaseModel):
    unread_count: int


class MarkAllReadResponse(BaseModel):
    marked_count: int


class NotificationPreferenceResponse(ORMModel):
    user_id: uuid.UUID
    in_app_enabled: bool
    email_enabled: bool
    donations_enabled: bool
    food_safety_enabled: bool
    ngo_matching_enabled: bool
    logistics_enabled: bool
    verification_enabled: bool
    ai_agents_enabled: bool
    account_security_enabled: bool
    updated_at: datetime | None = None


class NotificationPreferenceUpdate(BaseModel):
    in_app_enabled: bool
    email_enabled: bool
    donations_enabled: bool
    food_safety_enabled: bool
    ngo_matching_enabled: bool
    logistics_enabled: bool
    verification_enabled: bool
    ai_agents_enabled: bool
    account_security_enabled: bool
