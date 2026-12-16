"""Agent 3 — NGO Matching Agent."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select

from app.agents.base import AgentExecutionContext, BaseAgent
from app.agents.schemas import (
    ExecutionStatus,
    NgoEligibilityResult,
    NgoMatchingInput,
    NgoMatchingOutput,
    ToolDefinition,
)
from app.database.models import (
    Location,
    NgoAcceptedCategory,
    NgoAvailability,
    NgoCapacity,
    NgoProfile,
    NgoServiceArea,
)
from app.schemas.matching import MatchingRequestCreate
from app.services.donations import get_donation
from app.services.matching import _haversine_km, create_matching_request


class NgoMatchingAgent(BaseAgent[NgoMatchingInput, NgoMatchingOutput]):
    agent_id = "ngo_matching"
    name = "NGO Matching"
    description = (
        "Ranks verified NGOs using real service areas, accepted food categories, capacity, and availability "
        "with explainable inclusion and exclusion reasons."
    )
    responsibilities = [
        "Evaluate verified NGO profiles against donation location, categories, weight, and pickup window.",
        "Produce explainable inclusion and exclusion reasons without fabricating capacity or availability.",
        "Persist matching requests through the authorised matching service when requested.",
    ]
    tools = [
        ToolDefinition(
            name="get_donation",
            description="Retrieve donation details, items, and pickup window.",
            service_name="app.services.donations.get_donation",
        ),
        ToolDefinition(
            name="create_matching_request",
            description="Persist matching request and ranked candidates.",
            service_name="app.services.matching.create_matching_request",
        ),
    ]
    requires_human_approval = True
    input_model = NgoMatchingInput
    output_model = NgoMatchingOutput

    async def execute(
        self, payload: NgoMatchingInput, ctx: AgentExecutionContext
    ) -> tuple[ExecutionStatus, NgoMatchingOutput, list[str], list[str]]:
        donation = await get_donation(ctx.db, ctx.current_user, payload.donation_id)
        tools_invoked = ["get_donation"]
        warnings: list[str] = []
        missing_info: list[str] = []

        if payload.persist_request:
            req = await create_matching_request(
                ctx.db,
                ctx.current_user,
                MatchingRequestCreate(donation_id=donation.id, criteria=payload.criteria),
            )
            tools_invoked.append("create_matching_request")
            candidates = [
                NgoEligibilityResult(
                    ngo_profile_id=c.ngo_profile_id,
                    eligible=True,
                    rank=c.rank,
                    score=c.score,
                    distance_km=c.distance_km,
                    inclusion_reasons=[c.rationale or "Meets verified NGO, service area, category, capacity, and availability checks."],
                )
                for c in req.candidates
            ]
            return (
                "completed",
                NgoMatchingOutput(
                    donation_id=donation.id,
                    donation_status=donation.status,
                    persisted_matching_request_id=req.id,
                    eligible_candidates=candidates,
                    excluded_ngos=[],
                    missing_information=missing_info,
                    recommended_actions=["Record an authorised MatchDecision to confirm an NGO match."],
                    match_confirmed=False,
                ),
                tools_invoked,
                warnings,
            )

        # Read-only explainable eligibility evaluation
        pickup_loc = (
            await ctx.db.execute(select(Location).where(Location.id == donation.pickup_location_id))
        ).scalar_one()
        item_categories = {item.food_category_id for item in donation.items}
        item_storages = {item.storage_requirement for item in donation.items}
        pickup_dow = donation.pickup_window_start.weekday()
        pickup_date = donation.pickup_window_start.date()

        ngos = (
            await ctx.db.execute(select(NgoProfile).where(NgoProfile.is_verified.is_(True)))
        ).scalars().all()
        if not ngos:
            missing_info.append("No verified NGOs found in database.")

        eligible: list[tuple[Decimal, NgoEligibilityResult]] = []
        excluded: list[NgoEligibilityResult] = []

        for ngo in ngos:
            reasons_out: list[str] = []
            reasons_in: list[str] = ["Verified NGO profile"]

            areas = (
                await ctx.db.execute(
                    select(NgoServiceArea).where(
                        NgoServiceArea.ngo_profile_id == ngo.id,
                        NgoServiceArea.is_active.is_(True),
                    )
                )
            ).scalars().all()
            min_dist: float | None = None
            for area in areas:
                dist = _haversine_km(
                    float(pickup_loc.latitude),
                    float(pickup_loc.longitude),
                    float(area.center_latitude),
                    float(area.center_longitude),
                )
                if dist <= float(area.max_radius_km) and (min_dist is None or dist < min_dist):
                    min_dist = dist
            if min_dist is None:
                reasons_out.append("Pickup location outside active NGO service area.")
            else:
                reasons_in.append(f"Within service area ({round(min_dist, 2)} km)")

            accepted_cats = set(
                (
                    await ctx.db.execute(
                        select(NgoAcceptedCategory.food_category_id).where(
                            NgoAcceptedCategory.ngo_profile_id == ngo.id
                        )
                    )
                )
                .scalars()
                .all()
            )
            if not item_categories.issubset(accepted_cats):
                reasons_out.append("Does not accept all donation food categories.")
            else:
                reasons_in.append("Accepts all donation food categories")

            capacities = (
                await ctx.db.execute(
                    select(NgoCapacity).where(
                        NgoCapacity.ngo_profile_id == ngo.id,
                        NgoCapacity.effective_date == pickup_date,
                        NgoCapacity.storage_type.in_(item_storages),
                    )
                )
            ).scalars().all()
            total_avail = sum((c.available_capacity_kg for c in capacities), Decimal("0.00"))
            if total_avail < donation.total_estimated_weight_kg:
                reasons_out.append(
                    f"Insufficient capacity on {pickup_date} ({total_avail} kg < {donation.total_estimated_weight_kg} kg)."
                )
            else:
                reasons_in.append(f"Available capacity {total_avail} kg on {pickup_date}")

            avail_rows = (
                await ctx.db.execute(
                    select(NgoAvailability).where(
                        NgoAvailability.ngo_profile_id == ngo.id,
                        NgoAvailability.day_of_week == pickup_dow,
                        NgoAvailability.is_active.is_(True),
                    )
                )
            ).scalars().all()
            if not avail_rows:
                reasons_out.append(f"No active receiving availability on weekday {pickup_dow}.")
            else:
                reasons_in.append(f"{len(avail_rows)} active availability window(s)")

            if reasons_out:
                excluded.append(
                    NgoEligibilityResult(
                        ngo_profile_id=ngo.id,
                        eligible=False,
                        exclusion_reasons=reasons_out,
                    )
                )
            else:
                assert min_dist is not None
                dist_score = max(0.0, 50.0 - min_dist)
                cap_score = min(50.0, float(total_avail / max(donation.total_estimated_weight_kg, Decimal("1.00"))) * 25.0)
                score = Decimal(str(round(min(100.0, dist_score + cap_score), 2)))
                eligible.append(
                    (
                        score,
                        NgoEligibilityResult(
                            ngo_profile_id=ngo.id,
                            eligible=True,
                            score=score,
                            distance_km=Decimal(str(round(min_dist, 2))),
                            inclusion_reasons=reasons_in,
                        ),
                    )
                )

        eligible.sort(key=lambda item: item[0], reverse=True)
        ranked_candidates: list[NgoEligibilityResult] = []
        for idx, (_, res) in enumerate(eligible, start=1):
            res.rank = idx
            ranked_candidates.append(res)

        actions = (
            ["Persist matching request via persist_request=true once donation is approved, then record human MatchDecision."]
            if ranked_candidates
            else ["No eligible NGOs matched; review NGO capacity, availability, or service areas."]
        )

        return (
            "completed",
            NgoMatchingOutput(
                donation_id=donation.id,
                donation_status=donation.status,
                persisted_matching_request_id=None,
                eligible_candidates=ranked_candidates,
                excluded_ngos=excluded,
                missing_information=missing_info,
                recommended_actions=actions,
                match_confirmed=False,
            ),
            tools_invoked,
            warnings,
        )
