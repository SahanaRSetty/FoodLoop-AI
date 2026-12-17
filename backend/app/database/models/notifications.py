"""In-app notification and user notification preference ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.database.models.identity import User
    from app.database.models.organisations import Organisation

NOTIFICATION_CATEGORIES: tuple[str, ...] = (
    "donations",
    "food_safety",
    "ngo_matching",
    "logistics",
    "verification",
    "ai_agents",
    "account",
)

_CATEGORIES_SQL = ", ".join(f"'{c}'" for c in NOTIFICATION_CATEGORIES)


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persistent user notification with idempotent event key and strict ownership."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("recipient_user_id", "event_key", name="uq_notifications_recipient_event_key"),
        Index("ix_notifications_recipient_read_created", "recipient_user_id", "is_read", "created_at"),
        CheckConstraint(f"category IN ({_CATEGORIES_SQL})", name="category_valid"),
        CheckConstraint("length(trim(title)) > 0", name="title_nonempty"),
        CheckConstraint("length(trim(message)) > 0", name="message_nonempty"),
        CheckConstraint("length(trim(event_key)) > 0", name="event_key_nonempty"),
    )

    recipient_user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    notification_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    related_entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    related_entity_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    action_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    event_key: Mapped[str] = mapped_column(String(160), nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false", index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    recipient: Mapped[User] = relationship()
    organisation: Mapped[Organisation | None] = relationship()


class NotificationPreference(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-user notification channel and category preferences."""

    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    donations_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    food_safety_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    ngo_matching_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    logistics_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    verification_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    ai_agents_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    account_security_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    user: Mapped[User] = relationship()
