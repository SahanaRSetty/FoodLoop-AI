"""Agent 4 — Logistics Optimization Agent."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.agents.base import AgentExecutionContext, BaseAgent
from app.agents.schemas import (
    ExecutionStatus,
    LogisticsOptimizationInput,
    LogisticsOptimizationOutput,
    SuggestedPickupSchedule,
    ToolDefinition,
)
from app.core.config import get_settings
from app.database.models import Location, NgoProfile, PickupPlan
from app.schemas.routing import RouteOptimizeRequest
from app.services.donations import get_donation
from app.services.logistics import list_transport_partners, list_vehicles
from app.services.routing import optimize_route


class LogisticsOptimizationAgent(BaseAgent[LogisticsOptimizationInput, LogisticsOptimizationOutput]):
    agent_id = "logistics_optimization"
    name = "Logistics Optimization"
    description = (
        "Evaluates pickup/dropoff locations, time windows, storage requirements, and vehicle capacity "
        "to propose a simulated pickup plan without fabricating live traffic."
    )
    responsibilities = [
        "Analyse pickup and NGO drop-off locations and pickup time windows.",
        "Check storage requirements (refrigeration) and payload capacity against active vehicles.",
        "Propose a clearly labelled SIMULATION schedule without mutating assignments.",
    ]
    tools = [
        ToolDefinition(
            name="get_donation",
            description="Retrieve donation location, weight, and storage requirements.",
            service_name="app.services.donations.get_donation",
        ),
        ToolDefinition(
            name="list_transport_partners",
            description="Retrieve active transport partners filtered by simulation mode.",
            service_name="app.services.logistics.list_transport_partners",
        ),
        ToolDefinition(
            name="list_vehicles",
            description="Retrieve active vehicles and payload/refrigeration capabilities.",
            service_name="app.services.logistics.list_vehicles",
        ),
    ]
    requires_human_approval = False
    input_model = LogisticsOptimizationInput
    output_model = LogisticsOptimizationOutput

    async def execute(
        self, payload: LogisticsOptimizationInput, ctx: AgentExecutionContext
    ) -> tuple[ExecutionStatus, LogisticsOptimizationOutput, list[str], list[str]]:
        settings = get_settings()
        donation = await get_donation(ctx.db, ctx.current_user, payload.donation_id)
        is_demo_filter = True if settings.transport_mode == "simulation" else None
        partners = await list_transport_partners(ctx.db, is_demo=is_demo_filter)
        vehicles = await list_vehicles(ctx.db)
        tools_invoked = ["get_donation", "list_transport_partners", "list_vehicles"]

        partner_ids = {p.id for p in partners}
        eligible_mode_vehicles = [v for v in vehicles if v.partner_id in partner_ids]

        storages = sorted({i.storage_requirement for i in donation.items})
        needs_cold = any(s in ("chilled", "frozen") for s in storages)
        compatible_vehicles = [
            v
            for v in eligible_mode_vehicles
            if v.max_payload_kg >= donation.total_estimated_weight_kg
            and (not needs_cold or v.is_refrigerated)
        ]

        existing_plans = (
            await ctx.db.execute(select(PickupPlan).where(PickupPlan.donation_id == donation.id))
        ).scalars().all()

        missing: list[str] = []
        warnings: list[str] = []
        ngo_ids = [payload.ngo_profile_id] if payload.ngo_profile_id is not None else []
        if not ngo_ids:
            missing.append("ngo_profile_id not provided to determine drop-off location.")

        route_rec = await optimize_route(
            ctx.db,
            ctx.current_user,
            RouteOptimizeRequest(
                donation_ids=[donation.id],
                ngo_profile_ids=ngo_ids,
                vehicle_id=compatible_vehicles[0].id if compatible_vehicles else None,
                use_external_routing=False,
            ),
        )
        tools_invoked.append("optimize_route")
        warnings.extend(route_rec.warnings)
        warnings.extend(route_rec.infeasibility_reasons)

        if not compatible_vehicles:
            warnings.append("No compatible vehicles found matching payload and refrigeration requirements.")

        suggested: SuggestedPickupSchedule | None = None
        if route_rec.dropoff_locations:
            suggested = SuggestedPickupSchedule(
                pickup_location_id=route_rec.pickup_locations[0].location_id,
                dropoff_location_id=route_rec.dropoff_locations[0].location_id,
                scheduled_pickup_at=donation.pickup_window_start,
                scheduled_dropoff_at=donation.pickup_window_start + timedelta(minutes=route_rec.estimated_duration_min),
                estimated_distance_km=route_rec.estimated_distance_km,
                estimated_duration_min=route_rec.estimated_duration_min,
                route_label=route_rec.simulation_label,
                route_provider_used=route_rec.routing_provider,
            )

        feasibility = (
            f"Evaluated in {settings.transport_mode.upper()} mode: {len(compatible_vehicles)} compatible vehicle(s) "
            f"available for {donation.total_estimated_weight_kg} kg (cold_required={needs_cold})."
        )
        actions = (
            ["Create pickup plan via POST /api/v1/logistics/pickup-plans."]
            if suggested and compatible_vehicles
            else ["Resolve missing drop-off location or vehicle capacity before scheduling pickup."]
        )

        return (
            "completed",
            LogisticsOptimizationOutput(
                donation_id=donation.id,
                transport_mode=settings.transport_mode,
                suggested_plan=suggested,
                storage_requirements=storages,
                required_payload_kg=donation.total_estimated_weight_kg,
                compatible_vehicle_count=len(compatible_vehicles),
                existing_pickup_plan_ids=[p.id for p in existing_plans],
                conflicts_and_warnings=warnings,
                missing_information=missing,
                feasibility_explanation=feasibility,
                recommended_actions=actions,
            ),
            tools_invoked,
            warnings,
        )
