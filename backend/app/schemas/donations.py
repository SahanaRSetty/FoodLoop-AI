"""Schemas for food categories, donations, donation items, and status history."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.database.models.constants import STORAGE_REQUIREMENTS
from app.schemas.common import ORMModel


class FoodCategoryCreate(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    default_storage: str
    default_shelf_life_hours: int = Field(gt=0)
    is_perishable: bool = True

    @field_validator("default_storage")
    @classmethod
    def _validate_default_storage(cls, value: str) -> str:
        if value not in STORAGE_REQUIREMENTS:
            raise ValueError(f"Invalid default_storage; must be one of {STORAGE_REQUIREMENTS}")
        return value


class FoodCategoryResponse(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    default_storage: str
    default_shelf_life_hours: int
    is_perishable: bool
    is_active: bool


class DonationItemCreate(BaseModel):
    food_category_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    quantity: Decimal = Field(gt=0)
    unit: str = Field(default="kg", min_length=1, max_length=32)
    estimated_weight_kg: Decimal = Field(ge=0)
    storage_requirement: str
    prepared_at: datetime | None = None
    use_by_at: datetime | None = None
    temperature_celsius: Decimal | None = None
    allergens: list[str] | None = None
    packaging_condition: str | None = Field(default=None, max_length=100)

    @field_validator("storage_requirement")
    @classmethod
    def _validate_storage(cls, value: str) -> str:
        if value not in STORAGE_REQUIREMENTS:
            raise ValueError(f"Invalid storage_requirement; must be one of {STORAGE_REQUIREMENTS}")
        return value


class DonationItemResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    food_category_id: uuid.UUID
    name: str
    quantity: Decimal
    unit: str
    estimated_weight_kg: Decimal
    storage_requirement: str
    prepared_at: datetime | None
    use_by_at: datetime | None
    temperature_celsius: Decimal | None
    allergens: list[str] | None
    packaging_condition: str | None


class DonationCreate(BaseModel):
    donor_organisation_id: uuid.UUID
    pickup_location_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    pickup_window_start: datetime
    pickup_window_end: datetime
    expires_at: datetime | None = None
    items: list[DonationItemCreate] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_windows(self) -> "DonationCreate":
        if self.pickup_window_end <= self.pickup_window_start:
            raise ValueError("pickup_window_end must be after pickup_window_start")
        return self


class DonationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    pickup_window_start: datetime | None = None
    pickup_window_end: datetime | None = None
    expires_at: datetime | None = None


class DonationItemSafetyUpdate(BaseModel):
    allergens: list[str] | None = None
    packaging_condition: str | None = Field(default=None, max_length=100)
    prepared_at: datetime | None = None
    use_by_at: datetime | None = None

    @field_validator("allergens")
    @classmethod
    def _validate_allergens(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned: list[str] = []
        seen: set[str] = set()
        for entry in value:
            item = entry.strip()
            if not item:
                raise ValueError("Allergen entries must not be blank")
            if len(item) > 64:
                raise ValueError("Each allergen entry must be at most 64 characters")
            key = item.lower()
            if key not in seen:
                seen.add(key)
                cleaned.append(item)
        return cleaned

    @field_validator("packaging_condition")
    @classmethod
    def _validate_packaging_condition(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("packaging_condition cannot be blank")
        return stripped

    @model_validator(mode="after")
    def _validate_dates(self) -> "DonationItemSafetyUpdate":
        if self.prepared_at is not None and self.use_by_at is not None and self.use_by_at < self.prepared_at:
            raise ValueError("use_by_at must be on or after prepared_at")
        return self


class DonationActionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class DonationStatusHistoryResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    from_status: str | None
    to_status: str
    actor_type: str
    actor_user_id: uuid.UUID | None
    actor_ref: str | None
    reason: str | None
    created_at: datetime


class DonationResponse(ORMModel):
    id: uuid.UUID
    donor_organisation_id: uuid.UUID
    created_by_user_id: uuid.UUID
    pickup_location_id: uuid.UUID
    title: str
    description: str | None
    status: str
    total_estimated_weight_kg: Decimal
    pickup_window_start: datetime
    pickup_window_end: datetime
    expires_at: datetime | None
    is_demo: bool
    items: list[DonationItemResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
