"""Typed input, output, metadata, and execution result schemas for all seven AI agents."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field

TOutput = TypeVar("TOutput")

ExecutionMode = Literal["deterministic", "llm_assisted"]
ExecutionStatus = Literal["completed", "failed", "needs_human_review", "blocked"]


class ToolDefinition(BaseModel):
    name: str
    description: str
    service_name: str


class AgentMetadata(BaseModel):
    agent_id: str
    name: str
    description: str
    responsibilities: list[str]
    tools: list[ToolDefinition]
    supported_execution_modes: list[ExecutionMode]
    requires_human_approval: bool
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class AgentExecutionRequest(BaseModel):
    input: dict[str, Any] = Field(default_factory=dict)
    execution_mode: ExecutionMode = "deterministic"


class AgentExecutionResult(BaseModel, Generic[TOutput]):
    execution_id: uuid.UUID
    agent_id: str
    agent_name: str
    status: ExecutionStatus
    execution_mode: ExecutionMode
    llm_used: bool
    executed_by_user_id: uuid.UUID
    started_at: datetime
    completed_at: datetime
    duration_ms: float
    tools_invoked: list[str]
    output: TOutput | None = None
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


# ------------------------------------------------------------------
# Agent 1 — Surplus Food Analysis
# ------------------------------------------------------------------
class SurplusFoodAnalysisInput(BaseModel):
    donation_id: uuid.UUID


class CategorySummaryItem(BaseModel):
    category_code: str | None
    category_name: str | None
    item_count: int
    total_estimated_weight_kg: Decimal


class SurplusFoodAnalysisOutput(BaseModel):
    donation_id: uuid.UUID
    donation_title: str
    donation_status: str
    item_count: int
    declared_total_weight_kg: Decimal
    summed_item_weight_kg: Decimal
    category_summary: list[CategorySummaryItem]
    missing_information: list[str]
    data_quality_warnings: list[str]
    requires_donor_clarification: bool
    recommended_next_actions: list[str]
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str


# ------------------------------------------------------------------
# Agent 2 — Food Safety Compliance
# ------------------------------------------------------------------
class FoodSafetyComplianceInput(BaseModel):
    donation_id: uuid.UUID
    record_assessment: bool = False


class RuleEvaluationDetail(BaseModel):
    rule_id: uuid.UUID
    rule_code: str
    title: str
    source_name: str
    authority: str
    jurisdiction: str | None
    document_url: str | None
    outcome: Literal["passed", "failed", "unevaluated"]
    explanation: str


class FoodSafetyComplianceOutput(BaseModel):
    donation_id: uuid.UUID
    permitted_verdict: Literal["pass_pending_human", "fail", "needs_info", "needs_human_review"]
    human_review_required: bool = True
    rule_evaluations: list[RuleEvaluationDetail]
    supporting_evidence_ids: list[uuid.UUID]
    missing_information: list[str]
    warnings: list[str]
    recommended_human_actions: list[str]
    recorded_assessment_id: uuid.UUID | None = None


# ------------------------------------------------------------------
# Agent 3 — NGO Matching
# ------------------------------------------------------------------
class NgoMatchingInput(BaseModel):
    donation_id: uuid.UUID
    persist_request: bool = False
    criteria: dict[str, Any] | None = None


class NgoEligibilityResult(BaseModel):
    ngo_profile_id: uuid.UUID
    eligible: bool
    rank: int | None = None
    score: Decimal | None = None
    distance_km: Decimal | None = None
    inclusion_reasons: list[str] = Field(default_factory=list)
    exclusion_reasons: list[str] = Field(default_factory=list)


class NgoMatchingOutput(BaseModel):
    donation_id: uuid.UUID
    donation_status: str
    persisted_matching_request_id: uuid.UUID | None = None
    eligible_candidates: list[NgoEligibilityResult]
    excluded_ngos: list[NgoEligibilityResult]
    missing_information: list[str]
    recommended_actions: list[str]
    match_confirmed: bool = False


# ------------------------------------------------------------------
# Agent 4 — Logistics Optimization
# ------------------------------------------------------------------
class LogisticsOptimizationInput(BaseModel):
    donation_id: uuid.UUID
    ngo_profile_id: uuid.UUID | None = None


class SuggestedPickupSchedule(BaseModel):
    pickup_location_id: uuid.UUID
    dropoff_location_id: uuid.UUID | None
    scheduled_pickup_at: datetime
    scheduled_dropoff_at: datetime
    estimated_distance_km: Decimal | None
    estimated_duration_min: int | None
    route_label: str = "SIMULATION"
    route_provider_used: str = "haversine_deterministic"


class LogisticsOptimizationOutput(BaseModel):
    donation_id: uuid.UUID
    transport_mode: str
    suggested_plan: SuggestedPickupSchedule | None
    storage_requirements: list[str]
    required_payload_kg: Decimal
    compatible_vehicle_count: int
    existing_pickup_plan_ids: list[uuid.UUID]
    conflicts_and_warnings: list[str]
    missing_information: list[str]
    feasibility_explanation: str
    recommended_actions: list[str]


# ------------------------------------------------------------------
# Agent 5 — Transportation Coordination
# ------------------------------------------------------------------
class TransportationCoordinationInput(BaseModel):
    donation_id: uuid.UUID
    pickup_plan_id: uuid.UUID | None = None


class PartnerVehicleRecommendation(BaseModel):
    partner_id: uuid.UUID
    partner_name: str
    is_demo: bool
    vehicle_id: uuid.UUID | None
    vehicle_type: str | None
    max_payload_kg: Decimal | None
    is_refrigerated: bool | None
    simulation_label: str


class TransportationCoordinationOutput(BaseModel):
    donation_id: uuid.UUID
    transport_mode: str
    simulation_label: str
    assignment_readiness: Literal["ready", "blocked", "already_assigned"]
    recommendations: list[PartnerVehicleRecommendation]
    existing_assignment_ids: list[uuid.UUID]
    scheduling_conflicts: list[str]
    operational_warnings: list[str]


# ------------------------------------------------------------------
# Agent 6 — Distribution Verification
# ------------------------------------------------------------------
class DistributionVerificationInput(BaseModel):
    donation_id: uuid.UUID


class DistributionVerificationOutput(BaseModel):
    donation_id: uuid.UUID
    donation_is_demo: bool
    delivery_confirmation_count: int
    verification_record_count: int
    expected_weight_kg: Decimal
    latest_received_weight_kg: Decimal | None
    discrepancy_pct: Decimal | None
    within_tolerance: bool | None
    eligible_for_verified_metrics: bool
    duplicate_warnings: list[str]
    missing_evidence: list[str]
    human_verification_required: bool = True
    recommended_human_action: str


# ------------------------------------------------------------------
# Agent 7 — Impact Analytics
# ------------------------------------------------------------------
class ImpactAnalyticsInput(BaseModel):
    donation_id: uuid.UUID | None = None


class ImpactAnalyticsOutput(BaseModel):
    total_real_donations: int
    total_real_estimated_weight_kg: Decimal
    verified_distributions_count: int
    verified_weight_kg: Decimal
    verified_beneficiaries_reached: int
    participating_verified_ngos: int
    real_estimated_meals: Decimal
    real_estimated_co2e_kg: Decimal
    real_estimated_water_liters: Decimal
    simulated_estimated_meals: Decimal
    simulated_assignments_count: int
    demo_donations_count: int
    available_assumption_sets: list[str]
    data_quality_warnings: list[str]
    metric_source_explanation: str
