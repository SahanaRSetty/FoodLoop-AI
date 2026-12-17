"""Notification API endpoints: listing, unread count, read/delete, and user preferences."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.schemas.common import MessageResponse
from app.schemas.notifications import (
    MarkAllReadResponse,
    NotificationCategory,
    NotificationListResponse,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdate,
    NotificationResponse,
    UnreadCountResponse,
)
from app.services.notifications import (
    delete_notification,
    get_or_create_preferences,
    get_unread_count,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    update_preferences,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationListResponse)
async def get_notifications(
    category: NotificationCategory | None = Query(default=None),
    unread_only: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationListResponse:
    """List paginated notifications owned by the authenticated user."""
    items, total, unread_count = await list_notifications(
        db,
        current.user.id,
        category=category,
        unread_only=unread_only,
        limit=limit,
        offset=offset,
    )
    return NotificationListResponse(
        items=[NotificationResponse.model_validate(item) for item in items],
        total=total,
        unread_count=unread_count,
        limit=limit,
        offset=offset,
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
async def unread_notification_count(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UnreadCountResponse:
    """Return the authenticated user's current unread notification count."""
    count = await get_unread_count(db, current.user.id)
    return UnreadCountResponse(unread_count=count)


@router.patch("/read-all", response_model=MarkAllReadResponse)
async def read_all_notifications(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MarkAllReadResponse:
    """Mark all unread notifications for the authenticated user as read."""
    marked = await mark_all_notifications_read(db, current.user.id)
    return MarkAllReadResponse(marked_count=marked)


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
async def read_notification(
    notification_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationResponse:
    """Mark a single notification owned by the authenticated user as read."""
    notif = await mark_notification_read(db, current.user.id, notification_id)
    return NotificationResponse.model_validate(notif)


@router.delete("/{notification_id}", response_model=MessageResponse, status_code=status.HTTP_200_OK)
async def dismiss_notification(
    notification_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Dismiss/delete a notification owned by the authenticated user."""
    await delete_notification(db, current.user.id, notification_id)
    return MessageResponse(message="Notification dismissed")


@router.get("/preferences", response_model=NotificationPreferenceResponse)
async def get_notification_preferences(
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferenceResponse:
    """Retrieve the authenticated user's notification channel and category preferences."""
    pref = await get_or_create_preferences(db, current.user.id)
    return NotificationPreferenceResponse.model_validate(pref)


@router.put("/preferences", response_model=NotificationPreferenceResponse)
async def put_notification_preferences(
    payload: NotificationPreferenceUpdate,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferenceResponse:
    """Update the authenticated user's notification preferences."""
    pref = await update_preferences(db, current.user.id, payload)
    return NotificationPreferenceResponse.model_validate(pref)
