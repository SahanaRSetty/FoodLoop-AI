"""Schemas for organisations, memberships, locations, and donor profiles."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.database.models.constants import ORGANISATION_TYPES, ORG_MEMBERSHIP_ROLES
from app.schemas.common import ORMModel


class OrganisationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    org_type: str
    registration_number: str | None = Field(default=None, max_length=100)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=255)

    @field_validator("org_type")
    @classmethod
    def _validate_org_type(cls, value: str) -> str:
        if value not in ORGANISATION_TYPES:
            raise ValueError(f"Invalid org_type; must be one of {ORGANISATION_TYPES}")
        return value


class OrganisationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    registration_number: str | None = Field(default=None, max_length=100)
    contact_email: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None


class OrganisationResponse(ORMModel):
    id: uuid.UUID
    name: str
    org_type: str
    registration_number: str | None
    contact_email: str | None
    contact_phone: str | None
    website: str | None
    is_active: bool
    is_demo: bool
    created_at: datetime
    updated_at: datetime


class MembershipCreate(BaseModel):
    user_id: uuid.UUID
    role: str = "staff"

    @field_validator("role")
    @classmethod
    def _validate_role(cls, value: str) -> str:
        if value not in ORG_MEMBERSHIP_ROLES:
            raise ValueError(f"Invalid membership role; must be one of {ORG_MEMBERSHIP_ROLES}")
        return value


class MembershipUpdate(BaseModel):
    role: str | None = None
    is_active: bool | None = None

    @field_validator("role")
    @classmethod
    def _validate_role(cls, value: str | None) -> str | None:
        if value is not None and value not in ORG_MEMBERSHIP_ROLES:
            raise ValueError(f"Invalid membership role; must be one of {ORG_MEMBERSHIP_ROLES}")
        return value


class MembershipResponse(ORMModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    user_id: uuid.UUID
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class LocationCreate(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    address_line_1: str = Field(min_length=1, max_length=255)
    address_line_2: str | None = Field(default=None, max_length=255)
    city: str = Field(min_length=1, max_length=100)
    region: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=32)
    country_code: str = Field(default="US", min_length=2, max_length=2)
    latitude: Decimal = Field(ge=-90, le=90)
    longitude: Decimal = Field(ge=-180, le=180)
    access_instructions: str | None = None
    is_primary: bool = False


class LocationResponse(ORMModel):
    id: uuid.UUID
    organisation_id: uuid.UUID | None
    label: str
    address_line_1: str
    address_line_2: str | None
    city: str
    region: str | None
    postal_code: str | None
    country_code: str
    latitude: Decimal
    longitude: Decimal
    access_instructions: str | None
    is_primary: bool
    created_at: datetime


class DonorProfileUpsert(BaseModel):
    donor_category: str = Field(min_length=1, max_length=64)
    food_license_number: str | None = Field(default=None, max_length=100)
    default_pickup_location_id: uuid.UUID | None = None
    typical_surplus_kg_per_week: Decimal | None = Field(default=None, ge=0)
    operating_hours: dict | None = None


class DonorProfileResponse(ORMModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    donor_category: str
    food_license_number: str | None
    default_pickup_location_id: uuid.UUID | None
    typical_surplus_kg_per_week: Decimal | None
    operating_hours: dict | None
    created_at: datetime
    updated_at: datetime
