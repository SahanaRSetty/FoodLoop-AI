"""Pydantic schemas for operational exception management."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

EXCEPTION_TYPES = (
    "no_eligible_vehicle",
    "no_available_partner",
    "vehicle_capacity_exceeded",
    "storage_incompatibility",
    "pickup_window_missed",
    "donation_expired",
    "pickup_failed",
    "delivery_delayed",
    "delivery_failed",
    "route_unavailable",
    "routing_provider_timeout",
    "missing_delivery_confirmation",
    "weight_discrepancy",
    "duplicate_evidence",
    "unauthorised_verification_attempt",
)


class OperationalExceptionCreate(BaseModel):
    donation_id: uuid.UUID | None = None
    assignment_id: uuid.UUID | None = None
    exception_type: str = Field(min_length=1, max_length=64)
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    description: str = Field(min_length=1)
    responsible_actor: str = Field(default="operations_team", min_length=1, max_length=100)
    recommended_action: str = Field(min_length=1)


class OperationalExceptionResolve(BaseModel):
    status: Literal["acknowledged", "resolved", "escalated"] = "resolved"
    resolution_notes: str = Field(min_length=1)


class OperationalExceptionResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID | None
    assignment_id: uuid.UUID | None
    exception_type: str
    severity: str
    description: str
    detected_at: datetime
    current_status: str
    responsible_actor: str
    recommended_action: str
    resolution_notes: str | None
    resolved_by_user_id: uuid.UUID | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
