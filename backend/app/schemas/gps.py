"""Pydantic schemas for Phase 21 live GPS tracking, device auth, and route progress."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel


class GpsDeviceRegisterRequest(BaseModel):
    device_identifier: str = Field(min_length=3, max_length=100)
    label: str = Field(min_length=2, max_length=200)
    partner_id: uuid.UUID
    vehicle_id: uuid.UUID
    device_metadata: dict[str, Any] | None = None

    @field_validator("device_identifier", "label")
    @classmethod
    def _strip_nonempty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty")
        return cleaned


class GpsDeviceStatusUpdate(BaseModel):
    is_active: bool
    reason: str = Field(min_length=3, max_length=500)


class GpsDeviceRevokeRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class GpsDeviceResponse(ORMModel):
    id: uuid.UUID
    device_identifier: str
    label: str
    partner_id: uuid.UUID
    vehicle_id: uuid.UUID
    credential_prefix: str
    is_active: bool
    is_revoked: bool
    revoked_at: datetime | None
    revoked_reason: str | None
    last_seen_at: datetime | None
    device_metadata: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class GpsDeviceWithSecretResponse(GpsDeviceResponse):
    """Returned ONLY once on initial registration or credential rotation."""

    device_secret: str


class GpsLocationIngestRequest(BaseModel):
    assignment_id: uuid.UUID
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    recorded_at: datetime
    speed_kmh: float | None = Field(default=None, ge=0.0, le=300.0)
    heading_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    accuracy_m: float | None = Field(default=None, ge=0.0, le=50000.0)

    @field_validator("recorded_at")
    @classmethod
    def _require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at must be timezone-aware")
        return value


class GpsLocationBatchIngestRequest(BaseModel):
    locations: list[GpsLocationIngestRequest] = Field(min_length=1, max_length=200)


class GpsLocationResponse(ORMModel):
    id: uuid.UUID
    device_id: uuid.UUID | None
    assignment_id: uuid.UUID
    vehicle_id: uuid.UUID | None
    latitude: Decimal
    longitude: Decimal
    recorded_at: datetime
    received_at: datetime
    speed_kmh: Decimal | None
    heading_deg: Decimal | None
    accuracy_m: Decimal | None
    provider_source: Literal["simulation", "device", "manual_test"]
    validation_status: str
    created_at: datetime


class GpsLocationBatchIngestResponse(BaseModel):
    accepted: int
    duplicates_skipped: int
    rejected: int
    errors: list[str] = Field(default_factory=list)


class GpsTrackingStatusResponse(BaseModel):
    configured_mode: Literal["simulation", "device", "manual_test"]
    provider_name: str
    stale_after_seconds: int
    max_speed_kmh: float
    active_devices: int
    revoked_devices: int


class GpsRouteStopProgress(BaseModel):
    stop_type: Literal["pickup", "dropoff"]
    location_id: uuid.UUID
    label: str
    city: str
    latitude: Decimal
    longitude: Decimal
    status: Literal["completed", "pending"]


class GpsAssignmentProgressResponse(BaseModel):
    assignment_id: uuid.UUID
    assignment_status: str
    execution_mode: str
    tracking_source_badge: Literal["LIVE GPS", "SIMULATION", "MANUAL TEST"]
    device_id: uuid.UUID | None = None
    device_connected: bool
    is_stale: bool
    last_gps_update_at: datetime | None = None
    latest_location: GpsLocationResponse | None = None
    stops: list[GpsRouteStopProgress] = Field(default_factory=list)
    completed_stops: int = 0
    total_stops: int = 0
    progress_pct: int = 0
    remaining_distance_km: float | None = None
    estimated_duration_min: int | None = None
    estimated_arrival_at: datetime | None = None
    is_road_distance: bool = False
    estimate_note: str | None = None
    delivery_confirmed: bool = False
