"""Schemas for impact analytics, assumption sets, verified vs estimated metrics, and reporting."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ImpactAssumptionSetCreate(BaseModel):
    version_code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    source_citation: str = Field(min_length=1)
    kg_per_meal: Decimal = Field(gt=0)
    co2e_kg_per_kg_food: Decimal = Field(ge=0)
    water_liters_per_kg_food: Decimal = Field(ge=0)


class ImpactAssumptionSetResponse(ORMModel):
    id: uuid.UUID
    version_code: str
    name: str
    source_citation: str | None
    kg_per_meal: Decimal
    co2e_kg_per_kg_food: Decimal
    water_liters_per_kg_food: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ImpactEstimateCreate(BaseModel):
    donation_id: uuid.UUID
    assumption_set_id: uuid.UUID


class ImpactEstimateResponse(ORMModel):
    id: uuid.UUID
    donation_id: uuid.UUID
    assumption_set_id: uuid.UUID
    is_based_on_verified: bool
    is_simulated: bool
    estimated_meals: Decimal
    estimated_co2e_kg: Decimal
    estimated_water_liters: Decimal
    calculation_details: dict | None
    created_at: datetime


class VerifiedDistributionSummary(BaseModel):
    total_verified_distributions: int
    total_verified_deliveries: int
    total_verified_weight_kg: Decimal
    total_beneficiaries_reached: int
    participating_verified_ngos: int
    verified_meals_supported: Decimal | None = None
    verified_meals_assumption_version: str | None = None


class EstimatedImpactSummary(BaseModel):
    real_estimated_meals: Decimal
    real_estimated_co2e_kg: Decimal
    real_estimated_water_liters: Decimal
    simulated_estimated_meals: Decimal
    simulated_estimated_co2e_kg: Decimal
    simulated_estimated_water_liters: Decimal
    assumption_sets_used: list[str] = Field(default_factory=list)


class SimulatedActivitySummary(BaseModel):
    demo_donations_count: int
    simulated_assignments_count: int
    simulated_deliveries_count: int
    simulated_weight_kg: Decimal
    simulation_records_count: int


class TimeSeriesImpactPoint(BaseModel):
    date: date
    verified_weight_kg: Decimal
    estimated_meals: Decimal
    simulated_deliveries: int


class CategoryImpactItem(BaseModel):
    category_code: str
    category_name: str
    item_count: int
    estimated_weight_kg: Decimal


class NgoImpactItem(BaseModel):
    ngo_profile_id: uuid.UUID
    organisation_id: uuid.UUID
    ngo_type: str
    is_verified: bool
    verified_distribution_count: int
    verified_weight_kg: Decimal
    beneficiaries_reached: int


class ImpactAnalyticsSummaryResponse(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    total_real_donations: int
    total_real_estimated_weight_kg: Decimal
    donations_by_status: dict[str, int]
    verified_ngo_count: int
    verified_distributions: VerifiedDistributionSummary
    estimated_impact: EstimatedImpactSummary
    simulated_activity: SimulatedActivitySummary
    rescued_over_time: list[TimeSeriesImpactPoint] = Field(default_factory=list)
    by_food_category: list[CategoryImpactItem] = Field(default_factory=list)
    data_limitations: list[str] = Field(default_factory=list)
    generated_at: datetime
