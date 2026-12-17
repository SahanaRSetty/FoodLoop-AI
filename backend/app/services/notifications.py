"""Notification service: creation, idempotency, ownership, preferences, and email dispatch."""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, ForbiddenError, NotFoundError
from app.database.models import (
    Notification,
    NotificationPreference,
    OrganisationMembership,
    Role,
    User,
    UserPlatformRole,
)
from app.database.models.notifications import NOTIFICATION_CATEGORIES
from app.schemas.notifications import NotificationPreferenceUpdate
from app.services.email import EmailDeliveryError, send_notification_email

logger = logging.getLogger(__name__)

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(password|secret|token|api_key|authorization|cookie|verification_url|credential)",
    re.IGNORECASE,
)

_CATEGORY_PREF_ATTR: dict[str, str] = {
    "donations": "donations_enabled",
    "food_safety": "food_safety_enabled",
    "ngo_matching": "ngo_matching_enabled",
    "logistics": "logistics_enabled",
    "verification": "verification_enabled",
    "ai_agents": "ai_agents_enabled",
    "account": "account_security_enabled",
}

_SECURITY_CRITICAL_TYPES: frozenset[str] = frozenset({"email_verified", "security_alert", "account_status_changed"})


def validate_action_url(action_url: str | None) -> str | None:
    """Allow only safe, relative internal application paths (e.g., `/donations`)."""
    if action_url is None:
        return None
    cleaned = action_url.strip()
    if not cleaned:
        return None
    if (
        not cleaned.startswith("/")
        or cleaned.startswith("//")
        or "://" in cleaned
        or "\\" in cleaned
        or any(ord(ch) < 32 for ch in cleaned)
        or len(cleaned) > 255
    ):
        raise BadRequestError("Notification action_url must be a valid internal path", code="invalid_action_url")
    return cleaned


def sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any] | None:
    """Recursively strip sensitive keys from notification metadata."""
    if metadata is None:
        return None

    def _clean(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                str(k): _clean(v)
                for k, v in value.items()
                if not _SENSITIVE_KEY_PATTERN.search(str(k))
            }
        if isinstance(value, list):
            return [_clean(item) for item in value]
        return value

    cleaned = _clean(metadata)
    return cleaned if isinstance(cleaned, dict) else None


def _is_category_enabled(pref: NotificationPreference | None, category: str, *, is_security_critical: bool) -> bool:
    if is_security_critical:
        return True
    if pref is None:
        return True
    attr = _CATEGORY_PREF_ATTR.get(category)
    if attr is None:
        return True
    return bool(getattr(pref, attr, True))


async def get_or_create_preferences(db: AsyncSession, user_id: uuid.UUID) -> NotificationPreference:
    """Fetch the user's notification preferences, creating safe defaults if absent."""
    pref = (
        await db.execute(select(NotificationPreference).where(NotificationPreference.user_id == user_id))
    ).scalar_one_or_none()
    if pref is not None:
        return pref

    stmt = (
        pg_insert(NotificationPreference)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            in_app_enabled=True,
            email_enabled=False,
            donations_enabled=True,
            food_safety_enabled=True,
            ngo_matching_enabled=True,
            logistics_enabled=True,
            verification_enabled=True,
            ai_agents_enabled=True,
            account_security_enabled=True,
        )
        .on_conflict_do_nothing(index_elements=["user_id"])
    )
    await db.execute(stmt)
    await db.commit()
    return (
        await db.execute(select(NotificationPreference).where(NotificationPreference.user_id == user_id))
    ).scalar_one()


async def update_preferences(
    db: AsyncSession,
    user_id: uuid.UUID,
    payload: NotificationPreferenceUpdate,
) -> NotificationPreference:
    """Update the authenticated user's notification preferences."""
    pref = await get_or_create_preferences(db, user_id)
    for field, value in payload.model_dump().items():
        setattr(pref, field, value)
    await db.commit()
    await db.refresh(pref)
    return pref


async def create_notifications_for_users(
    db: AsyncSession,
    *,
    recipient_user_ids: Sequence[uuid.UUID],
    organisation_id: uuid.UUID | None = None,
    notification_type: str,
    category: str,
    title: str,
    message: str,
    event_key: str,
    related_entity_type: str | None = None,
    related_entity_id: uuid.UUID | None = None,
    action_url: str | None = None,
    metadata: dict[str, Any] | None = None,
    is_security_critical: bool = False,
) -> list[uuid.UUID]:
    """Create idempotent in-app notifications within the caller's transaction."""
    if category not in NOTIFICATION_CATEGORIES:
        raise BadRequestError(f"Invalid notification category '{category}'", code="invalid_category")

    unique_ids = list(dict.fromkeys(recipient_user_ids))
    if not unique_ids:
        return []

    safe_url = validate_action_url(action_url)
    safe_meta = sanitize_metadata(metadata)
    clean_title = title.strip()[:200]
    clean_message = message.strip()
    clean_event_key = event_key.strip()[:160]
    if not clean_title or not clean_message or not clean_event_key:
        raise BadRequestError("Notification title, message, and event_key must be non-empty")

    # Load active recipients and their preferences in a single query (no N+1)
    rows = (
        await db.execute(
            select(User.id, NotificationPreference)
            .outerjoin(NotificationPreference, NotificationPreference.user_id == User.id)
            .where(User.id.in_(unique_ids), User.is_active.is_(True))
        )
    ).all()

    values_to_insert: list[dict[str, Any]] = []
    for uid, pref in rows:
        if pref is not None and not pref.in_app_enabled and not is_security_critical:
            continue
        if not _is_category_enabled(pref, category, is_security_critical=is_security_critical):
            continue
        values_to_insert.append(
            {
                "id": uuid.uuid4(),
                "recipient_user_id": uid,
                "organisation_id": organisation_id,
                "notification_type": notification_type.strip()[:64],
                "category": category,
                "title": clean_title,
                "message": clean_message,
                "related_entity_type": related_entity_type,
                "related_entity_id": related_entity_id,
                "action_url": safe_url,
                "event_key": clean_event_key,
                "metadata_json": safe_meta,
                "is_read": False,
                "email_sent": False,
            }
        )

    if not values_to_insert:
        return []

    stmt = (
        pg_insert(Notification)
        .values(values_to_insert)
        .on_conflict_do_nothing(index_elements=["recipient_user_id", "event_key"])
        .returning(Notification.id)
    )
    created_ids = list((await db.execute(stmt)).scalars().all())
    return created_ids


async def notify_org_members(
    db: AsyncSession,
    *,
    organisation_id: uuid.UUID,
    exclude_user_id: uuid.UUID | None = None,
    notification_type: str,
    category: str,
    title: str,
    message: str,
    event_key: str,
    related_entity_type: str | None = None,
    related_entity_id: uuid.UUID | None = None,
    action_url: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> list[uuid.UUID]:
    """Create notifications for all active members of `organisation_id`."""
    member_ids = list(
        (
            await db.execute(
                select(OrganisationMembership.user_id).where(
                    OrganisationMembership.organisation_id == organisation_id,
                    OrganisationMembership.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    if exclude_user_id is not None:
        member_ids = [uid for uid in member_ids if uid != exclude_user_id]

    return await create_notifications_for_users(
        db,
        recipient_user_ids=member_ids,
        organisation_id=organisation_id,
        notification_type=notification_type,
        category=category,
        title=title,
        message=message,
        event_key=event_key,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        action_url=action_url,
        metadata=metadata,
    )


async def notify_role_holders(
    db: AsyncSession,
    *,
    role_names: Sequence[str],
    exclude_user_id: uuid.UUID | None = None,
    organisation_id: uuid.UUID | None = None,
    notification_type: str,
    category: str,
    title: str,
    message: str,
    event_key: str,
    related_entity_type: str | None = None,
    related_entity_id: uuid.UUID | None = None,
    action_url: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> list[uuid.UUID]:
    """Create notifications for users holding any active, non-expired role in `role_names`."""
    now = datetime.now(timezone.utc)
    stmt = (
        select(UserPlatformRole.user_id)
        .join(Role, Role.id == UserPlatformRole.role_id)
        .where(
            Role.name.in_(list(role_names)),
            UserPlatformRole.is_active.is_(True),
            or_(UserPlatformRole.expires_at.is_(None), UserPlatformRole.expires_at > now),
        )
        .distinct()
    )
    user_ids = list((await db.execute(stmt)).scalars().all())
    if exclude_user_id is not None:
        user_ids = [uid for uid in user_ids if uid != exclude_user_id]

    return await create_notifications_for_users(
        db,
        recipient_user_ids=user_ids,
        organisation_id=organisation_id,
        notification_type=notification_type,
        category=category,
        title=title,
        message=message,
        event_key=event_key,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        action_url=action_url,
        metadata=metadata,
    )


async def dispatch_notification_emails(db: AsyncSession, notification_ids: Sequence[uuid.UUID]) -> None:
    """Best-effort email dispatch after transaction commit.

    Only sends when the recipient has `email_verified=True`, `email_enabled=True`,
    and the category preference is enabled (or notification is security-critical).
    SMTP failures never roll back or remove the in-app notification.
    """
    if not notification_ids:
        return

    rows = (
        await db.execute(
            select(Notification, User, NotificationPreference)
            .join(User, User.id == Notification.recipient_user_id)
            .outerjoin(NotificationPreference, NotificationPreference.user_id == User.id)
            .where(
                Notification.id.in_(list(notification_ids)),
                Notification.email_sent.is_(False),
                User.is_active.is_(True),
                User.email_verified.is_(True),
            )
        )
    ).all()

    sent_ids: list[uuid.UUID] = []
    for notif, user, pref in rows:
        if pref is None or not pref.email_enabled:
            continue
        is_critical = notif.notification_type in _SECURITY_CRITICAL_TYPES
        if not _is_category_enabled(pref, notif.category, is_security_critical=is_critical):
            continue
        try:
            await send_notification_email(
                to_email=user.email,
                full_name=user.full_name,
                title=notif.title,
                message=notif.message,
                category=notif.category,
                action_url=notif.action_url,
            )
            sent_ids.append(notif.id)
        except EmailDeliveryError:
            logger.warning("Retaining in-app notification %s after SMTP delivery failure", notif.id)

    if sent_ids:
        now = datetime.now(timezone.utc)
        await db.execute(
            update(Notification)
            .where(Notification.id.in_(sent_ids))
            .values(email_sent=True, email_sent_at=now)
        )
        await db.commit()


async def list_notifications(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    category: str | None = None,
    unread_only: bool = False,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Notification], int, int]:
    """Return paginated notifications, total matching count, and total unread count for `user_id`."""
    if category is not None and category not in NOTIFICATION_CATEGORIES:
        raise BadRequestError(f"Invalid notification category '{category}'", code="invalid_category")

    base_filters = [Notification.recipient_user_id == user_id]
    if category is not None:
        base_filters.append(Notification.category == category)
    if unread_only:
        base_filters.append(Notification.is_read.is_(False))

    items = list(
        (
            await db.execute(
                select(Notification)
                .where(*base_filters)
                .order_by(Notification.created_at.desc(), Notification.id.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    total = int((await db.execute(select(func.count(Notification.id)).where(*base_filters))).scalar_one())
    unread_count = await get_unread_count(db, user_id)
    return items, total, unread_count


async def get_unread_count(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Return total unread notification count for `user_id`."""
    return int(
        (
            await db.execute(
                select(func.count(Notification.id)).where(
                    Notification.recipient_user_id == user_id,
                    Notification.is_read.is_(False),
                )
            )
        ).scalar_one()
    )


async def mark_notification_read(
    db: AsyncSession,
    user_id: uuid.UUID,
    notification_id: uuid.UUID,
) -> Notification:
    """Mark a single notification as read, enforcing ownership and concurrency safety."""
    notif = (
        await db.execute(
            select(Notification).where(Notification.id == notification_id).with_for_update()
        )
    ).scalar_one_or_none()
    if notif is None:
        raise NotFoundError("Notification not found")
    if notif.recipient_user_id != user_id:
        raise ForbiddenError("You do not have access to this notification", code="notification_access_denied")

    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(notif)
    return notif


async def mark_all_notifications_read(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Mark all unread notifications for `user_id` as read and return updated count."""
    now = datetime.now(timezone.utc)
    result = await db.execute(
        update(Notification)
        .where(Notification.recipient_user_id == user_id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=now)
    )
    await db.commit()
    return int(result.rowcount or 0)


async def delete_notification(
    db: AsyncSession,
    user_id: uuid.UUID,
    notification_id: uuid.UUID,
) -> None:
    """Dismiss/delete a notification owned by `user_id`."""
    notif = (
        await db.execute(select(Notification).where(Notification.id == notification_id))
    ).scalar_one_or_none()
    if notif is None:
        raise NotFoundError("Notification not found")
    if notif.recipient_user_id != user_id:
        raise ForbiddenError("You do not have access to this notification", code="notification_access_denied")

    await db.execute(
        delete(Notification).where(
            Notification.id == notification_id,
            Notification.recipient_user_id == user_id,
        )
    )
    await db.commit()
