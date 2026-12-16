"""Agent 7 — Impact Analytics Agent."""

from __future__ import annotations

from app.agents.base import AgentExecutionContext, BaseAgent
from app.agents.schemas import (
    ExecutionStatus,
    ImpactAnalyticsInput,
    ImpactAnalyticsOutput,
    ToolDefinition,
)
from app.services.donations import get_donation
from app.services.impact import get_impact_summary, list_assumption_sets


class ImpactAnalyticsAgent(BaseAgent[ImpactAnalyticsInput, ImpactAnalyticsOutput]):
    agent_id = "impact_analytics"
    name = "Impact Analytics Agent"
    description = (
        "Produces transparent impact summaries from real database records, strictly separating "
        "verified distributions, estimated impact, and simulated activity."
    )
    responsibilities = [
        "Summarise verified distributions, estimated impact, and simulated activity separately.",
        "Use only configured impact assumption sets without inventing environmental or meal figures.",
        "Disclose missing or insufficient data clearly.",
    ]
    tools = [
        ToolDefinition(
            name="get_impact_summary",
            description="Retrieve separated verified, estimated, and simulated impact metrics.",
            service_name="app.services.impact.get_impact_summary",
        ),
        ToolDefinition(
            name="list_assumption_sets",
            description="Retrieve configured impact assumption sets.",
            service_name="app.services.impact.list_assumption_sets",
        ),
        ToolDefinition(
            name="get_donation",
            description="Optionally verify access to a specific donation.",
            service_name="app.services.donations.get_donation",
        ),
    ]
    requires_human_approval = False
    input_model = ImpactAnalyticsInput
    output_model = ImpactAnalyticsOutput

    async def execute(
        self, payload: ImpactAnalyticsInput, ctx: AgentExecutionContext
    ) -> tuple[ExecutionStatus, ImpactAnalyticsOutput, list[str], list[str]]:
        tools_invoked = ["get_impact_summary", "list_assumption_sets"]
        if payload.donation_id is not None:
            await get_donation(ctx.db, ctx.current_user, payload.donation_id)
            tools_invoked.append("get_donation")

        summary = await get_impact_summary(ctx.db)
        assumptions = await list_assumption_sets(ctx.db)
        warnings: list[str] = list(summary.data_limitations)

        explanation = (
            "Verified metrics include only non-demo, non-simulated rows in verified_distributions "
            "backed by counts_toward_verified_metrics=true. Estimated metrics use configured "
            "impact_assumption_sets and remain separated between real and simulated activity."
        )

        return (
            "completed",
            ImpactAnalyticsOutput(
                total_real_donations=summary.total_real_donations,
                total_real_estimated_weight_kg=summary.total_real_estimated_weight_kg,
                verified_distributions_count=summary.verified_distributions.total_verified_distributions,
                verified_weight_kg=summary.verified_distributions.total_verified_weight_kg,
                verified_beneficiaries_reached=summary.verified_distributions.total_beneficiaries_reached,
                participating_verified_ngos=summary.verified_distributions.participating_verified_ngos,
                real_estimated_meals=summary.estimated_impact.real_estimated_meals,
                real_estimated_co2e_kg=summary.estimated_impact.real_estimated_co2e_kg,
                real_estimated_water_liters=summary.estimated_impact.real_estimated_water_liters,
                simulated_estimated_meals=summary.estimated_impact.simulated_estimated_meals,
                simulated_assignments_count=summary.simulated_activity.simulated_assignments_count,
                demo_donations_count=summary.simulated_activity.demo_donations_count,
                available_assumption_sets=[a.version_code for a in assumptions],
                data_quality_warnings=warnings,
                metric_source_explanation=explanation,
            ),
            tools_invoked,
            warnings,
        )
