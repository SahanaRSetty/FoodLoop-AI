"""Agent 5 — Transportation Coordination Agent."""

from __future__ import annotations

from sqlalchemy import select

from app.agents.base import AgentExecutionContext, BaseAgent
from app.agents.schemas import (
    ExecutionStatus,
    PartnerVehicleRecommendation,
    ToolDefinition,
    TransportationCoordinationInput,
    TransportationCoordinationOutput,
)
from app.core.config import get_settings
from app.database.models import TransportAssignment
from app.services.donations import get_donation
from app.services.logistics import get_pickup_plan, list_transport_partners, list_vehicles


class TransportationCoordinationAgent(
    BaseAgent[TransportationCoordinationInput, TransportationCoordinationOutput]
):
    agent_id = "transportation_coordination"
    name = "Transportation Coordination"
    description = (
        "Coordinates transport readiness using real partner, vehicle, and pickup-plan records "
        "while preserving SIMULATION mode."
    )
    responsibilities = [
        "Check transport partner and vehicle suitability against donation weight and storage.",
        "Detect existing assignment conflicts and readiness blockers.",
        "Preserve SIMULATION labelling and never fabricate live GPS or vehicle movement.",
    ]
    tools = [
        ToolDefinition(
            name="get_donation",
            description="Retrieve donation weight and storage metadata.",
            service_name="app.services.donations.get_donation",
        ),
        ToolDefinition(
            name="get_pickup_plan",
            description="Retrieve pickup plan schedule when provided.",
            service_name="app.services.logistics.get_pickup_plan",
        ),
        ToolDefinition(
            name="list_transport_partners",
            description="Retrieve active transport partners.",
            service_name="app.services.logistics.list_transport_partners",
        ),
        ToolDefinition(
            name="list_vehicles",
            description="Retrieve active vehicles.",
            service_name="app.services.logistics.list_vehicles",
        ),
    ]
    requires_human_approval = False
    input_model = TransportationCoordinationInput
    output_model = TransportationCoordinationOutput

    async def execute(
        self, payload: TransportationCoordinationInput, ctx: AgentExecutionContext
    ) -> tuple[ExecutionStatus, TransportationCoordinationOutput, list[str], list[str]]:
        settings = get_settings()
        sim_label = "SIMULATION" if settings.transport_mode == "simulation" else "LIVE"
        donation = await get_donation(ctx.db, ctx.current_user, payload.donation_id)
        tools_invoked = ["get_donation", "list_transport_partners", "list_vehicles"]

        if payload.pickup_plan_id is not None:
            await get_pickup_plan(ctx.db, ctx.current_user, payload.pickup_plan_id)
            tools_invoked.append("get_pickup_plan")

        is_demo_filter = True if settings.transport_mode == "simulation" else False
        partners = await list_transport_partners(ctx.db, is_demo=is_demo_filter)
        vehicles = await list_vehicles(ctx.db)

        existing_assignments = (
            await ctx.db.execute(
                select(TransportAssignment).where(TransportAssignment.donation_id == donation.id)
            )
        ).scalars().all()
        active_assignments = [
            a for a in existing_assignments if a.status not in ("declined", "failed", "cancelled")
        ]

        needs_cold = any(i.storage_requirement in ("chilled", "frozen") for i in donation.items)
        recommendations: list[PartnerVehicleRecommendation] = []
        for partner in partners:
            partner_vehicles = [
                v
                for v in vehicles
                if v.partner_id == partner.id
                and v.max_payload_kg >= donation.total_estimated_weight_kg
                and (not needs_cold or v.is_refrigerated)
            ]
            if partner_vehicles:
                for v in partner_vehicles:
                    recommendations.append(
                        PartnerVehicleRecommendation(
                            partner_id=partner.id,
                            partner_name=partner.name,
                            is_demo=partner.is_demo,
                            vehicle_id=v.id,
                            vehicle_type=v.vehicle_type,
                            max_payload_kg=v.max_payload_kg,
                            is_refrigerated=v.is_refrigerated,
                            simulation_label=sim_label,
                        )
                    )
            else:
                recommendations.append(
                    PartnerVehicleRecommendation(
                        partner_id=partner.id,
                        partner_name=partner.name,
                        is_demo=partner.is_demo,
                        vehicle_id=None,
                        vehicle_type=None,
                        max_payload_kg=None,
                        is_refrigerated=None,
                        simulation_label=sim_label,
                    )
                )

        conflicts: list[str] = []
        warnings: list[str] = []
        if settings.transport_mode == "simulation":
            warnings.append("TRANSPORT_MODE=simulation: assignments are SIMULATION only and never book real vehicles.")
        if active_assignments:
            conflicts.append(
                f"Donation already has {len(active_assignments)} active transport assignment(s)."
            )
        if not partners:
            warnings.append(f"No active {'demo ' if is_demo_filter else ''}transport partners available.")

        if active_assignments:
            readiness = "already_assigned"
        elif partners and not conflicts:
            readiness = "ready"
        else:
            readiness = "blocked"

        return (
            "completed",
            TransportationCoordinationOutput(
                donation_id=donation.id,
                transport_mode=settings.transport_mode,
                simulation_label=sim_label,
                assignment_readiness=readiness,  # type: ignore[arg-type]
                recommendations=recommendations,
                existing_assignment_ids=[a.id for a in existing_assignments],
                scheduling_conflicts=conflicts,
                operational_warnings=warnings,
            ),
            tools_invoked,
            warnings,
        )
