"""Agent 6 — Distribution Verification Agent."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select

from app.agents.base import AgentExecutionContext, BaseAgent
from app.agents.schemas import (
    DistributionVerificationInput,
    DistributionVerificationOutput,
    ExecutionStatus,
    ToolDefinition,
)
from app.core.config import get_settings
from app.database.models import (
    DeliveryConfirmation,
    DistributionVerification,
    TransportAssignment,
)
from app.services.donations import get_donation


class DistributionVerificationAgent(
    BaseAgent[DistributionVerificationInput, DistributionVerificationOutput]
):
    agent_id = "distribution_verification"
    name = "Distribution Verification"
    description = (
        "Collects delivery confirmations, checks quantity discrepancies, detects duplicates or simulation mode, "
        "and prepares recommendations for human verification. Never independently marks distributions verified."
    )
    responsibilities = [
        "Inspect delivery confirmations, transport assignments, and verification records.",
        "Calculate weight discrepancies against configured verification tolerance.",
        "Exclude demo and simulated deliveries from verified metrics and escalate to human verifiers.",
    ]
    tools = [
        ToolDefinition(
            name="get_donation",
            description="Retrieve donation expected weight and demo flag.",
            service_name="app.services.donations.get_donation",
        ),
    ]
    requires_human_approval = True
    input_model = DistributionVerificationInput
    output_model = DistributionVerificationOutput

    async def execute(
        self, payload: DistributionVerificationInput, ctx: AgentExecutionContext
    ) -> tuple[ExecutionStatus, DistributionVerificationOutput, list[str], list[str]]:
        settings = get_settings()
        donation = await get_donation(ctx.db, ctx.current_user, payload.donation_id)
        tools_invoked = ["get_donation"]

        confirmations = (
            await ctx.db.execute(
                select(DeliveryConfirmation)
                .where(DeliveryConfirmation.donation_id == donation.id)
                .order_by(DeliveryConfirmation.confirmed_at.desc())
            )
        ).scalars().all()

        assignments = (
            await ctx.db.execute(
                select(TransportAssignment).where(TransportAssignment.donation_id == donation.id)
            )
        ).scalars().all()
        verifications = (
            await ctx.db.execute(
                select(DistributionVerification).where(DistributionVerification.donation_id == donation.id)
            )
        ).scalars().all()

        missing_evidence: list[str] = []
        duplicate_warnings: list[str] = []
        warnings: list[str] = []

        if not confirmations:
            missing_evidence.append("No DeliveryConfirmation recorded yet.")
        if len(confirmations) > 1:
            duplicate_warnings.append(
                f"Multiple ({len(confirmations)}) delivery confirmations exist for this donation."
            )
        if len(verifications) > 1:
            duplicate_warnings.append(
                f"Multiple ({len(verifications)}) distribution verification records exist."
            )

        latest_weight = confirmations[0].received_weight_kg if confirmations else None
        discrepancy_pct: Decimal | None = None
        within_tolerance: bool | None = None
        if latest_weight is not None and donation.total_estimated_weight_kg > 0:
            diff = abs(donation.total_estimated_weight_kg - latest_weight)
            discrepancy_pct = ((diff / donation.total_estimated_weight_kg) * Decimal("100")).quantize(
                Decimal("0.01")
            )
            within_tolerance = float(discrepancy_pct) <= settings.verification_tolerance_pct
            if not within_tolerance:
                warnings.append(
                    f"Weight discrepancy {discrepancy_pct}% exceeds tolerance {settings.verification_tolerance_pct}%."
                )

        has_sim_only = any(a.execution_mode == "simulation" for a in assignments)
        eligible_for_metrics = (not donation.is_demo) and (not has_sim_only) and bool(confirmations)
        if donation.is_demo or has_sim_only:
            warnings.append("Demo or simulated delivery: cannot count toward verified distribution metrics.")

        if not confirmations:
            rec_action = "Await NGO delivery confirmation before submitting human verification."
        elif not eligible_for_metrics:
            rec_action = "Human reviewer may close as simulated/demo; do not count toward verified metrics."
        elif within_tolerance is False:
            rec_action = "Escalate quantity discrepancy to human verifier via POST /api/v1/verifications/{id}/review."
        else:
            rec_action = "Ready for accountable human verifier approval via POST /api/v1/verifications/{id}/review."

        return (
            "needs_human_review",
            DistributionVerificationOutput(
                donation_id=donation.id,
                donation_is_demo=donation.is_demo,
                delivery_confirmation_count=len(confirmations),
                verification_record_count=len(verifications),
                expected_weight_kg=donation.total_estimated_weight_kg,
                latest_received_weight_kg=latest_weight,
                discrepancy_pct=discrepancy_pct,
                within_tolerance=within_tolerance,
                eligible_for_verified_metrics=eligible_for_metrics,
                duplicate_warnings=duplicate_warnings,
                missing_evidence=missing_evidence,
                human_verification_required=True,
                recommended_human_action=rec_action,
            ),
            tools_invoked,
            warnings,
        )
