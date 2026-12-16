"""Pydantic schemas for Phase 11 route optimization and multi-stop planning."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class RouteStop(BaseModel):
    stop_order: int
    stop_type: Literal["pickup", "dropoff"]
    location_id: uuid.UUID
    label: str
    city: str
    latitude: Decimal
    longitude: Decimal
    donation_id: uuid.UUID | None = None
    ngo_profile_id: uuid.UUID | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None


class RouteOptimizeRequest(BaseModel):
    donation_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)
    ngo_profile_ids: list[uuid.UUID] = Field(default_factory=list)
    vehicle_id: uuid.UUID | None = None
    use_external_routing: bool = False


class RouteAlternative(BaseModel):
    label: str
    ordered_stops: list[RouteStop]
    estimated_distance_km: Decimal
    estimated_duration_min: int


class RouteRecommendationResponse(BaseModel):
    route_id: uuid.UUID
    route_status: Literal["feasible", "feasible_with_warnings", "infeasible"]
    execution_mode: str
    simulation_label: str
    ordered_stops: list[RouteStop]
    pickup_locations: list[RouteStop]
    dropoff_locations: list[RouteStop]
    estimated_distance_km: Decimal
    estimated_duration_min: int
    is_road_distance: bool
    assigned_vehicle_id: uuid.UUID | None = None
    capacity_utilization_pct: Decimal | None = None
    storage_requirements: list[str]
    warnings: list[str] = Field(default_factory=list)
    infeasibility_reasons: list[str] = Field(default_factory=list)
    alternatives: list[RouteAlternative] = Field(default_factory=list)
    routing_provider: str
    generated_at: datetime
