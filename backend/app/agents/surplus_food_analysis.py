"""Agent 1 — Surplus Food Analysis Agent."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from app.agents.base import AgentExecutionContext, BaseAgent
from app.agents.schemas import (
    CategorySummaryItem,
    ExecutionStatus,
    SurplusFoodAnalysisInput,
    SurplusFoodAnalysisOutput,
    ToolDefinition,
)
from app.services.donations import get_donation, list_food_categories


class SurplusFoodAnalysisAgent(BaseAgent[SurplusFoodAnalysisInput, SurplusFoodAnalysisOutput]):
    agent_id = "surplus_food_analysis"
    name = "Surplus Food Analysis"
    description = (
        "Analyses submitted surplus food donations, summarizes categories and weights, "
        "identifies missing information or inconsistencies, and flags items needing donor clarification."
    )
    responsibilities = [
        "Inspect donation details, items, categories, quantities, and pickup windows.",
        "Identify missing donation information and data-quality inconsistencies.",
        "Recommend next actions without inventing missing values or certifying food safety.",
    ]
    tools = [
        ToolDefinition(
            name="get_donation",
            description="Retrieve authorised donation details and line items.",
            service_name="app.services.donations.get_donation",
        ),
        ToolDefinition(
            name="list_food_categories",
            description="Retrieve active food category taxonomy.",
            service_name="app.services.donations.list_food_categories",
        ),
    ]
    requires_human_approval = False
    input_model = SurplusFoodAnalysisInput
    output_model = SurplusFoodAnalysisOutput

    async def execute(
        self, payload: SurplusFoodAnalysisInput, ctx: AgentExecutionContext
    ) -> tuple[ExecutionStatus, SurplusFoodAnalysisOutput, list[str], list[str]]:
        donation = await get_donation(ctx.db, ctx.current_user, payload.donation_id)
        categories = await list_food_categories(ctx.db)
        cat_map = {c.id: c for c in categories}
        tools_invoked = ["get_donation", "list_food_categories"]

        missing: list[str] = []
        warnings: list[str] = []

        if not donation.description:
            missing.append("donation.description")
        if donation.expires_at is None:
            missing.append("donation.expires_at")
        if not donation.items:
            missing.append("donation.items")

        by_cat: dict[str, dict] = defaultdict(lambda: {"code": None, "name": None, "count": 0, "weight": Decimal("0.00")})
        summed_weight = Decimal("0.00")

        for idx, item in enumerate(donation.items, start=1):
            summed_weight += item.estimated_weight_kg
            cat = cat_map.get(item.food_category_id)
            key = str(item.food_category_id)
            by_cat[key]["code"] = cat.code if cat else None
            by_cat[key]["name"] = cat.name if cat else None
            by_cat[key]["count"] += 1
            by_cat[key]["weight"] += item.estimated_weight_kg

            if item.use_by_at is None:
                missing.append(f"item[{idx}].use_by_at ({item.name})")
            if item.prepared_at is None:
                missing.append(f"item[{idx}].prepared_at ({item.name})")
            if item.allergens is None:
                missing.append(f"item[{idx}].allergens ({item.name})")
            if not item.packaging_condition:
                missing.append(f"item[{idx}].packaging_condition ({item.name})")
            if item.storage_requirement in ("chilled", "frozen", "hot_held") and item.temperature_celsius is None:
                missing.append(f"item[{idx}].temperature_celsius ({item.name})")

            if item.prepared_at and item.use_by_at and item.use_by_at <= item.prepared_at:
                warnings.append(f"Item '{item.name}' has use_by_at <= prepared_at.")
            if item.use_by_at and item.use_by_at <= donation.pickup_window_start:
                warnings.append(f"Item '{item.name}' expires before pickup_window_start.")

        if donation.total_estimated_weight_kg != summed_weight:
            warnings.append(
                f"Declared total_estimated_weight_kg ({donation.total_estimated_weight_kg}) differs from "
                f"summed item weights ({summed_weight})."
            )

        requires_clarification = bool(warnings) or len(missing) > 0
        actions: list[str] = []
        if missing:
            actions.append("Request donor clarification for missing item/expiry/allergen metadata.")
        if warnings:
            actions.append("Resolve data-quality warnings before food safety review.")
        if donation.status == "draft":
            actions.append("Submit donation via POST /api/v1/donations/{id}/submit when ready.")
        elif donation.status == "submitted":
            actions.append("Proceed to Food Safety Compliance evaluation.")

        confidence = max(0.3, round(1.0 - min(0.5, 0.05 * len(missing) + 0.15 * len(warnings)), 2))
        explanation = (
            f"Analysed {len(donation.items)} item(s) totalling {summed_weight} kg across "
            f"{len(by_cat)} food category(ies); found {len(missing)} missing field(s) and {len(warnings)} warning(s)."
        )

        output = SurplusFoodAnalysisOutput(
            donation_id=donation.id,
            donation_title=donation.title,
            donation_status=donation.status,
            item_count=len(donation.items),
            declared_total_weight_kg=donation.total_estimated_weight_kg,
            summed_item_weight_kg=summed_weight,
            category_summary=[
                CategorySummaryItem(
                    category_code=v["code"],
                    category_name=v["name"],
                    item_count=v["count"],
                    total_estimated_weight_kg=v["weight"],
                )
                for v in by_cat.values()
            ],
            missing_information=missing,
            data_quality_warnings=warnings,
            requires_donor_clarification=requires_clarification,
            recommended_next_actions=actions,
            confidence=confidence,
            explanation=explanation,
        )
        return "completed", output, tools_invoked, warnings
