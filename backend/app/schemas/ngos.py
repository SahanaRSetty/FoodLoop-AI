"""Schemas for NGO profiles, verifications, service areas, categories, capacity, and availability."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.database.models.constants import NGO_VERIFICATION_STATUSES, STORAGE_REQUIREMENTS
from app.schemas.common import ORMModel


class NgoProfileCreate(BaseModel):
    organisation_id: uuid.UUID
    ngo_type: str = Field(min_length=1, max_length=64)
    primary_location_id: uuid.UUID | None = None
    beneficiaries_served_daily: int = Field(default=0, ge=0)
    has_cold_storage: bool = False
    has_freezer_storage: bool = False
    accepts_prepared_food: bool = False


class NgoProfileUpdate(BaseModel):
    ngo_type: str | None = Field(default=None, min_length=1, max_length=64)
    primary_location_id: uuid.UUID | None = None
    beneficiaries_served_daily: int | None = Field(default=None, ge=0)
    has_cold_storage: bool | None = None
    has_freezer_storage: bool | None = None
    accepts_prepared_food: bool | None = None


class NgoProfileResponse(ORMModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    organisation_name: str | None = None
    is_demo: bool = False
    ngo_type: str
    primary_location_id: uuid.UUID | None
    beneficiaries_served_daily: int
    has_cold_storage: bool
    has_freezer_storage: bool
    accepts_prepared_food: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime


class NgoVerificationCreate(BaseModel):
    document_reference: str | None = Field(default=None, max_length=255)
    review_notes: str | None = None


class NgoVerificationUpdate(BaseModel):
    status: str
    review_notes: str | None = None
    expires_at: datetime | None = None

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        if value not in NGO_VERIFICATION_STATUSES:
            raise ValueError(f"Invalid NGO verification status; must be one of {NGO_VERIFICATION_STATUSES}")
        return value


class NgoVerificationResponse(ORMModel):
    id: uuid.UUID
    ngo_profile_id: uuid.UUID
    status: str
    submitted_by_user_id: uuid.UUID | None
    reviewed_by_user_id: uuid.UUID | None
    document_reference: str | None
    review_notes: str | None
    verified_at: datetime | None
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime


class NgoServiceAreaCreate(BaseModel):
    city: str = Field(min_length=1, max_length=100)
    region: str | None = Field(default=None, max_length=100)
    center_latitude: Decimal = Field(ge=-90, le=90)
    center_longitude: Decimal = Field(ge=-180, le=180)
    max_radius_km: Decimal = Field(gt=0)


class NgoServiceAreaResponse(ORMModel):
    id: uuid.UUID
    ngo_profile_id: uuid.UUID
    city: str
    region: str | None
    center_latitude: Decimal
    center_longitude: Decimal
    max_radius_km: Decimal
    is_active: bool


class NgoAcceptedCategoryCreate(BaseModel):
    food_category_id: uuid.UUID
    notes: str | None = None


class NgoAcceptedCategoryResponse(ORMModel):
    id: uuid.UUID
    ngo_profile_id: uuid.UUID
    food_category_id: uuid.UUID
    notes: str | None


class NgoCapacityUpsert(BaseModel):
    storage_type: str
    effective_date: date
    max_capacity_kg: Decimal = Field(gt=0)
    available_capacity_kg: Decimal = Field(ge=0)

    @field_validator("storage_type")
    @classmethod
    def _validate_storage(cls, value: str) -> str:
        if value not in STORAGE_REQUIREMENTS:
            raise ValueError(f"Invalid storage_type; must be one of {STORAGE_REQUIREMENTS}")
        return value

    @model_validator(mode="after")
    def _validate_capacity(self) -> "NgoCapacityUpsert":
        if self.available_capacity_kg > self.max_capacity_kg:
            raise ValueError("available_capacity_kg cannot exceed max_capacity_kg")
        return self


class NgoCapacityResponse(ORMModel):
    id: uuid.UUID
    ngo_profile_id: uuid.UUID
    storage_type: str
    effective_date: date
    max_capacity_kg: Decimal
    available_capacity_kg: Decimal


class NgoAvailabilityCreate(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    window_start: time
    window_end: time

    @model_validator(mode="after")
    def _validate_window(self) -> "NgoAvailabilityCreate":
        if self.window_end <= self.window_start:
            raise ValueError("window_end must be after window_start")
        return self


class NgoAvailabilityResponse(ORMModel):
    id: uuid.UUID
    ngo_profile_id: uuid.UUID
    day_of_week: int
    window_start: time
    window_end: time
    is_active: bool
