"""Pydantic schemas for Phase 22 transport provider & booking management."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel
from app.schemas.gps import GpsLocationResponse


class TransportProviderItemResponse(BaseModel):
    provider_id: str
    name: str
    provider_mode: Literal["simulation", "live"]
    is_available: bool
    is_default: bool
    description: str


class TransportProviderStatusResponse(BaseModel):
    active_provider_id: str
    active_mode: Literal["simulation", "live"]
    live_booking_enabled: bool = False
    sandbox_healthy: bool = True
    notice: str = "DEMO MODE — NO REAL VEHICLES ARE BOOKED OR DISPATCHED."
    providers: list[TransportProviderItemResponse] = Field(default_factory=list)


class TransportBookingCreateRequest(BaseModel):
    assignment_id: uuid.UUID
    vehicle_id: uuid.UUID | None = None
    provider_id: str = Field(default="simulation_sandbox", max_length=64)
    simulate_outcome: Literal["ok", "reject", "timeout", "error"] = "ok"
    notes: str | None = Field(default=None, max_length=500)


class TransportBookingConfirmRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class TransportBookingCancelRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Cancellation reason must be at least 5 characters")
        return cleaned


class TransportBookingRetryRequest(BaseModel):
    simulate_outcome: Literal["ok", "reject", "timeout", "error"] = "ok"
    reason: str | None = Field(default=None, max_length=500)


class TransportBookingStatusHistoryResponse(ORMModel):
    id: uuid.UUID
    booking_id: uuid.UUID
    from_status: str | None
    to_status: str
    actor_type: str
    actor_user_id: uuid.UUID | None
    reason: str | None
    simulation_label: str
    created_at: datetime


class TransportBookingResponse(ORMModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    partner_id: uuid.UUID
    vehicle_id: uuid.UUID | None
    provider_id: str
    provider_mode: str
    internal_reference: str
    provider_booking_reference: str | None
    status: str
    simulation_label: str
    pickup_location_id: uuid.UUID | None
    delivery_location_id: uuid.UUID | None
    scheduled_pickup_at: datetime | None
    estimated_delivery_at: datetime | None
    actual_pickup_at: datetime | None
    actual_completion_at: datetime | None
    cancelled_at: datetime | None
    cancellation_reason: str | None
    failure_reason: str | None
    request_metadata: dict[str, Any] | None
    response_metadata: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class TransportBookingDetailResponse(TransportBookingResponse):
    partner_name: str | None = None
    vehicle_type: str | None = None
    donation_id: uuid.UUID | None = None
    latest_gps_location: GpsLocationResponse | None = None
    gps_source_badge: str | None = None
    history: list[TransportBookingStatusHistoryResponse] = Field(default_factory=list)


class TransportBookingAdminStatsResponse(BaseModel):
    total_bookings: int
    active_bookings: int
    confirmed_bookings: int
    cancelled_bookings: int
    failed_bookings: int
    recent_failed_bookings: list[TransportBookingResponse] = Field(default_factory=list)
