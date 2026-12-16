"""Pydantic schemas for event-based pickup and delivery tracking."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

TRACKING_EVENT_TYPES = (
    "assignment_created",
    "pickup_scheduled",
    "driver_assigned",
    "vehicle_assigned",
    "pickup_started",
    "picked_up",
    "in_transit",
    "delivery_arrived",
    "delivered",
    "delayed",
    "failed",
    "cancelled",
)


class TrackingEventCreate(BaseModel):
    event_type: Literal[
        "assignment_created",
        "pickup_scheduled",
        "driver_assigned",
        "vehicle_assigned",
        "pickup_started",
        "picked_up",
        "in_transit",
        "delivery_arrived",
        "delivered",
        "delayed",
        "failed",
        "cancelled",
    ]
    reason: str | None = Field(default=None, max_length=500)
    driver_user_id: uuid.UUID | None = None
    vehicle_id: uuid.UUID | None = None
    metadata: dict[str, Any] | None = None


class TrackingTimelineItem(BaseModel):
    event_id: uuid.UUID
    event_type: str
    from_status: str | None = None
    to_status: str | None = None
    actor_type: str
    actor_user_id: uuid.UUID | None = None
    reason: str | None = None
    simulation_label: str
    occurred_at: datetime


class AssignmentTrackingResponse(BaseModel):
    assignment_id: uuid.UUID
    donation_id: uuid.UUID
    current_status: str
    execution_mode: str
    simulation_label: str
    tracking_mode: str = "event_based"
    gps_notice: str = "Event-based tracking only; live GPS coordinates are not configured."
    assigned_at: datetime | None
    picked_up_at: datetime | None
    delivered_at: datetime | None
    timeline: list[TrackingTimelineItem]
