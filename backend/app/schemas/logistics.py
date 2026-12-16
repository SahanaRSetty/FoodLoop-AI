"""Schemas for transport partners, vehicles, pickup plans, assignments, and simulations."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.database.models.constants import (
    ASSIGNMENT_STATUSES,
    EXECUTION_MODES,
    VEHICLE_TYPES,
)
from app.schemas.common import ORMModel


class TransportPartnerCreate(BaseModel):
    organisation_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=200)
    partner_type: str = Field(default="volunteer", max_length=32)
    contact_phone: str | None = Field(default=None, max_length=40)
    contact_email: str | None = Field(default=None, max_length=255)
    is_demo: bool = True


class TransportPartnerResponse(ORMModel):
    id: uuid.UUID
    organisation_id: uuid.UUID | None
    name: str
    partner_type: str
    contact_phone: str | None
    contact_email: str | None
    is_active: bool
    is_demo: bool
    created_at: datetime


class VehicleCreate(BaseModel):
    partner_id: uuid.UUID
    vehicle_type: str
    registration_plate: str | None = Field(default=None, max_length=32)
    max_payload_kg: Decimal = Field(gt=0)
    is_refrigerated: bool = False

    @field_validator("vehicle_type")
    @classmethod
    def _validate_vehicle_type(cls, value: str) -> str:
        if value not in VEHICLE_TYPES:
            raise ValueError(f"Invalid vehicle_type; must be one of {VEHICLE_TYPES}")
        return value


class VehicleResponse(ORMModel):
    id: uuid.UUID
    partner_id: uuid.UUID
    vehicle_type: str
    registration_plate: str | None
    max_payload_kg: Decimal
    is_refrigerated: bool
    is_active: bool


class PickupPlanCreate(BaseModel):
    donation_id: uuid.UUID
    ngo_profile_id: uuid.UUID
    pickup_location_id: uuid.UUID
    dropoff_location_id: uuid.UUID
    scheduled_pickup_at: datetime
    scheduled_dropoff_at: datetime
    estimated_distance_km: Decimal | None = Field(default=None, ge=0)
    estimated_duration_min: int | None = Field(default=None, ge=0)
    route_metadata: dict | None = None

    @model_validator(mode="after")
    def _validate_schedule(self) -> "PickupPlanCreate":
        if self.scheduled_dropoff_at < self.scheduled_pickup_at:
            raise ValueError("scheduled_dropoff_at must be >= scheduled_pickup_at")
        return self


class PickupPlanResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    ngo_profile_id: uuid.UUID
    pickup_location_id: uuid.UUID
    dropoff_location_id: uuid.UUID
    status: str
    scheduled_pickup_at: datetime
    scheduled_dropoff_at: datetime
    estimated_distance_km: Decimal | None
    estimated_duration_min: int | None
    route_metadata: dict | None
    created_at: datetime


class TransportAssignmentCreate(BaseModel):
    donation_id: uuid.UUID
    pickup_plan_id: uuid.UUID | None = None
    partner_id: uuid.UUID
    vehicle_id: uuid.UUID | None = None
    driver_user_id: uuid.UUID | None = None
    execution_mode: str = "simulation"
    notes: str | None = None

    @field_validator("execution_mode")
    @classmethod
    def _validate_mode(cls, value: str) -> str:
        if value not in EXECUTION_MODES:
            raise ValueError(f"Invalid execution_mode; must be one of {EXECUTION_MODES}")
        return value


class TransportAssignmentStatusUpdate(BaseModel):
    status: str
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        if value not in ASSIGNMENT_STATUSES:
            raise ValueError(f"Invalid assignment status; must be one of {ASSIGNMENT_STATUSES}")
        return value


class TransportAssignmentResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    pickup_plan_id: uuid.UUID | None
    partner_id: uuid.UUID
    vehicle_id: uuid.UUID | None
    driver_user_id: uuid.UUID | None
    execution_mode: str
    status: str
    assigned_at: datetime | None
    picked_up_at: datetime | None
    delivered_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class AssignmentStatusHistoryResponse(ORMModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    from_status: str | None
    to_status: str
    actor_type: str
    actor_user_id: uuid.UUID | None
    actor_ref: str | None
    reason: str | None
    created_at: datetime


class SimulationRecordCreate(BaseModel):
    event_type: str = Field(min_length=1, max_length=64)
    simulated_at: datetime
    payload: dict | None = None


class SimulationRecordResponse(ORMModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    simulation_label: str
    event_type: str
    simulated_at: datetime
    payload: dict | None
    created_at: datetime
