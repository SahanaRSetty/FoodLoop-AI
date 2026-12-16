"""Agent 2 — Food Safety Compliance Agent."""

from __future__ import annotations

from sqlalchemy import select

from app.agents.base import AgentExecutionContext, BaseAgent
from app.agents.schemas import (
    ExecutionStatus,
    FoodSafetyComplianceInput,
    FoodSafetyComplianceOutput,
    RuleEvaluationDetail,
    ToolDefinition,
)
from app.database.models import SafetyRuleSource
from app.schemas.safety import SafetyAssessmentCreate, SafetyRuleEvaluationInput
from app.services.donations import get_donation
from app.services.safety import (
    create_safety_assessment,
    list_safety_evidence,
    list_safety_rule_sources,
    list_safety_rules,
)


class FoodSafetyComplianceAgent(BaseAgent[FoodSafetyComplianceInput, FoodSafetyComplianceOutput]):
    agent_id = "food_safety_compliance"
    name = "Food Safety Compliance"
    description = (
        "Evaluates donation items and evidence against configured, sourced procedural food-safety rules "
        "and escalates to a human reviewer. Never issues a final 'safe' verdict."
    )
    responsibilities = [
        "Retrieve active safety rules and authoritative rule sources.",
        "Evaluate packaging, allergen labeling, storage documentation, and date-marking evidence.",
        "Escalate incomplete or uncertain donations to an authorized human reviewer.",
    ]
    tools = [
        ToolDefinition(
            name="get_donation",
            description="Retrieve donation and item metadata.",
            service_name="app.services.donations.get_donation",
        ),
        ToolDefinition(
            name="list_safety_rules",
            description="Retrieve active configured safety rules.",
            service_name="app.services.safety.list_safety_rules",
        ),
        ToolDefinition(
            name="list_safety_rule_sources",
            description="Retrieve authoritative rule source metadata.",
            service_name="app.services.safety.list_safety_rule_sources",
        ),
        ToolDefinition(
            name="list_safety_evidence",
            description="Retrieve uploaded safety evidence for the donation.",
            service_name="app.services.safety.list_safety_evidence",
        ),
        ToolDefinition(
            name="create_safety_assessment",
            description="Persist a non-final safety assessment via authorised service.",
            service_name="app.services.safety.create_safety_assessment",
        ),
    ]
    requires_human_approval = True
    input_model = FoodSafetyComplianceInput
    output_model = FoodSafetyComplianceOutput

    async def execute(
        self, payload: FoodSafetyComplianceInput, ctx: AgentExecutionContext
    ) -> tuple[ExecutionStatus, FoodSafetyComplianceOutput, list[str], list[str]]:
        donation = await get_donation(ctx.db, ctx.current_user, payload.donation_id)
        rules = await list_safety_rules(ctx.db)
        sources = await list_safety_rule_sources(ctx.db)
        evidence_items = await list_safety_evidence(ctx.db, ctx.current_user, payload.donation_id)
        tools_invoked = [
            "get_donation",
            "list_safety_rules",
            "list_safety_rule_sources",
            "list_safety_evidence",
        ]

        source_map: dict = {s.id: s for s in sources}
        missing_info: list[str] = []
        warnings: list[str] = []
        evaluations: list[RuleEvaluationDetail] = []
        rule_inputs: list[SafetyRuleEvaluationInput] = []

        if not rules:
            warnings.append("No active safety rules are configured; human review is mandatory.")

        for rule in rules:
            src: SafetyRuleSource | None = source_map.get(rule.source_id)
            src_name = src.name if src else "Unknown source"
            authority = src.authority if src else "Unknown authority"
            jurisdiction = src.jurisdiction if src else None
            doc_url = src.document_url if src else None

            outcome: str = "unevaluated"
            explanation = "Rule condition requires human reviewer assessment."

            if rule.rule_code == "RULE_PACKAGING_INTEGRITY":
                all_have_pkg = bool(donation.items) and all(bool(i.packaging_condition) for i in donation.items)
                if all_have_pkg:
                    outcome = "passed"
                    explanation = "All items have packaging_condition recorded for human verification."
                else:
                    outcome = "unevaluated"
                    explanation = "One or more items are missing packaging_condition."
                    missing_info.append("packaging_condition")
            elif rule.rule_code in ("RULE_ALLERGEN_DECLARATION", "RULE_FSSAI_ALLERGEN_DISCLOSURE"):
                all_have_allergens = bool(donation.items) and all(i.allergens is not None for i in donation.items)
                if all_have_allergens:
                    outcome = "passed"
                    explanation = "Allergen metadata is recorded on all items."
                else:
                    outcome = "unevaluated"
                    explanation = "Allergen declaration is missing on one or more items."
                    missing_info.append("allergens")
            elif rule.rule_code == "RULE_COLD_CHAIN_DOCUMENTATION":
                temp_items = [i for i in donation.items if i.storage_requirement in ("chilled", "frozen", "hot_held")]
                if not temp_items:
                    outcome = "passed"
                    explanation = "No temperature-controlled items in this donation."
                elif all(i.temperature_celsius is not None for i in temp_items):
                    outcome = "passed"
                    explanation = (
                        "Temperature readings are documented for all temperature-controlled items; "
                        "numeric jurisdiction thresholds are evaluated by human reviewer."
                    )
                else:
                    outcome = "unevaluated"
                    explanation = "Temperature documentation is missing for temperature-controlled items."
                    missing_info.append("temperature_celsius")
            elif rule.rule_code in ("RULE_USE_BY_DATE_VERIFICATION", "RULE_FSSAI_SURPLUS_SHELF_LIFE"):
                if donation.items and all(i.use_by_at is not None or i.prepared_at is not None for i in donation.items):
                    outcome = "passed"
                    explanation = "Preparation or use-by date marking is recorded on all items."
                else:
                    outcome = "unevaluated"
                    explanation = "Missing preparation and use-by date marking on one or more items."
                    missing_info.append("use_by_at / prepared_at")

            evaluations.append(
                RuleEvaluationDetail(
                    rule_id=rule.id,
                    rule_code=rule.rule_code,
                    title=rule.title,
                    source_name=src_name,
                    authority=authority,
                    jurisdiction=jurisdiction,
                    document_url=doc_url,
                    outcome=outcome,  # type: ignore[arg-type]
                    explanation=explanation,
                )
            )
            passed_flag: bool | None = True if outcome == "passed" else (False if outcome == "failed" else None)
            rule_inputs.append(
                SafetyRuleEvaluationInput(
                    safety_rule_id=rule.id,
                    passed=passed_flag,
                    notes=explanation,
                )
            )

        # NEVER emit 'safe'
        if any(e.outcome == "failed" for e in evaluations):
            verdict = "fail"
        elif missing_info:
            verdict = "needs_info"
        elif rules and all(e.outcome == "passed" for e in evaluations):
            verdict = "pass_pending_human"
        else:
            verdict = "needs_human_review"

        recommended_actions = [
            "Assign an active human_reviewer (not the donation creator) to review the latest assessment.",
        ]
        if missing_info:
            recommended_actions.append(f"Collect missing evidence/fields: {', '.join(sorted(set(missing_info)))}.")

        recorded_id = None
        if payload.record_assessment:
            assess_payload = SafetyAssessmentCreate(
                verdict=verdict,
                agent_name="food_safety_compliance_agent",
                rationale=(
                    f"Deterministic evaluation across {len(evaluations)} configured rule(s); "
                    f"verdict={verdict}. Human reviewer approval required."
                ),
                findings={"missing_information": sorted(set(missing_info)), "evidence_count": len(evidence_items)},
                rule_evaluations=rule_inputs,
            )
            saved = await create_safety_assessment(ctx.db, ctx.current_user, donation.id, assess_payload)
            recorded_id = saved.id
            tools_invoked.append("create_safety_assessment")

        output = FoodSafetyComplianceOutput(
            donation_id=donation.id,
            permitted_verdict=verdict,  # type: ignore[arg-type]
            human_review_required=True,
            rule_evaluations=evaluations,
            supporting_evidence_ids=[e.id for e in evidence_items],
            missing_information=sorted(set(missing_info)),
            warnings=warnings,
            recommended_human_actions=recommended_actions,
            recorded_assessment_id=recorded_id,
        )
        return "needs_human_review", output, tools_invoked, warnings
