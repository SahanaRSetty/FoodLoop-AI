"""LangGraph StateGraph coordinating all seven FoodLoop AI agents with conditional routing."""

from __future__ import annotations

import uuid
from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select

from app.agents.orchestrator.state import OrchestrationGraphState
from app.agents.registry import agent_registry
from app.database.models import AuditEvent, Donation, MatchDecision, MatchingCandidate, MatchingRequest

_POST_SAFETY_STATUSES = frozenset(
    {"approved", "matching", "matched", "pickup_scheduled", "in_transit", "delivered", "verified", "completed_simulated"}
)
_POST_MATCH_STATUSES = frozenset(
    {"matched", "pickup_scheduled", "in_transit", "delivered", "verified", "completed_simulated"}
)
_COMPLETED_DONATION_STATUSES = frozenset({"verified", "completed_simulated"})


async def _run_agent_step(
    state: OrchestrationGraphState,
    agent_id: str,
    raw_input: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    db = state["db"]
    current_user = state["current_user"]
    donation_uuid = uuid.UUID(state["donation_id"])

    db.add(
        AuditEvent(
            entity_type="orchestration_agent",
            entity_id=donation_uuid,
            action="agent_started",
            actor_type="user",
            actor_user_id=current_user.user.id,
            after_state={"workflow_id": state["workflow_id"], "agent_id": agent_id},
        )
    )
    await db.flush()

    res = await agent_registry.execute(
        agent_id,
        raw_input=raw_input,
        execution_mode=state["execution_mode"],
        db=db,
        current_user=current_user,
    )
    serialized = res.model_dump(mode="json")

    action_name = "agent_failed" if res.status == "failed" else "agent_completed"
    db.add(
        AuditEvent(
            entity_type="orchestration_agent",
            entity_id=donation_uuid,
            action=action_name,
            actor_type="user",
            actor_user_id=current_user.user.id,
            after_state={
                "workflow_id": state["workflow_id"],
                "agent_id": agent_id,
                "status": res.status,
                "execution_id": str(res.execution_id),
            },
        )
    )
    await db.flush()

    results = dict(state.get("agent_results", {}))
    results[agent_id] = serialized
    warnings = list(state.get("warnings", []))
    warnings.extend(res.warnings)

    errors = list(state.get("errors", []))
    if res.error:
        errors.append(f"{agent_id}: {res.error}")

    patch: dict[str, Any] = {
        "current_stage": agent_id,
        "agent_results": results,
        "warnings": warnings,
        "errors": errors,
    }
    if res.status == "failed":
        patch["overall_status"] = "failed"
    return patch, serialized


async def _node_surplus_food_analysis(state: OrchestrationGraphState) -> dict[str, Any]:
    patch, res = await _run_agent_step(
        state, "surplus_food_analysis", {"donation_id": state["donation_id"]}
    )
    if patch.get("overall_status") == "failed":
        return patch

    out = res.get("output") or {}
    patch["donation_status"] = out.get("donation_status", state.get("donation_status", ""))
    if state.get("stop_on_donor_clarification") and out.get("requires_donor_clarification"):
        patch["overall_status"] = "waiting_for_human"
        patch["pending_human_actions"] = ["donor_clarification"]
    return patch


async def _node_food_safety_compliance(state: OrchestrationGraphState) -> dict[str, Any]:
    db = state["db"]
    donation_uuid = uuid.UUID(state["donation_id"])
    donation = (await db.execute(select(Donation).where(Donation.id == donation_uuid))).scalar_one()
    patch, res = await _run_agent_step(
        state,
        "food_safety_compliance",
        {
            "donation_id": state["donation_id"],
            "record_assessment": bool(state.get("persist_safety_assessment", False)),
        },
    )
    if patch.get("overall_status") == "failed":
        return patch

    patch["donation_status"] = donation.status
    out = res.get("output") or {}
    if donation.status == "safety_rejected" or out.get("permitted_verdict") == "fail":
        patch["overall_status"] = "blocked"
        patch["pending_human_actions"] = []
    elif donation.status not in _POST_SAFETY_STATUSES:
        patch["overall_status"] = "waiting_for_human"
        patch["pending_human_actions"] = ["human_safety_review"]
    return patch


async def _node_ngo_matching(state: OrchestrationGraphState) -> dict[str, Any]:
    db = state["db"]
    donation_uuid = uuid.UUID(state["donation_id"])
    donation = (await db.execute(select(Donation).where(Donation.id == donation_uuid))).scalar_one()

    persist = bool(state.get("persist_matching_request", False)) and donation.status in ("approved", "matching")
    patch, res = await _run_agent_step(
        state,
        "ngo_matching",
        {"donation_id": state["donation_id"], "persist_request": persist},
    )
    if patch.get("overall_status") == "failed":
        return patch

    donation = (await db.execute(select(Donation).where(Donation.id == donation_uuid))).scalar_one()
    patch["donation_status"] = donation.status

    out = res.get("output") or {}
    candidates = out.get("eligible_candidates") or []
    selected_ngo = candidates[0]["ngo_profile_id"] if candidates else None

    # Check if an accepted MatchDecision already exists
    accepted = (
        await db.execute(
            select(MatchingCandidate.ngo_profile_id)
            .join(MatchDecision, MatchDecision.candidate_id == MatchingCandidate.id)
            .join(MatchingRequest, MatchingRequest.id == MatchingCandidate.matching_request_id)
            .where(
                MatchingRequest.donation_id == donation_uuid,
                MatchDecision.outcome == "accepted",
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if accepted is not None:
        selected_ngo = str(accepted)
    patch["selected_ngo_profile_id"] = selected_ngo

    if not candidates and donation.status not in _POST_MATCH_STATUSES:
        patch["overall_status"] = "blocked"
        patch["pending_human_actions"] = []
    elif donation.status not in _POST_MATCH_STATUSES:
        patch["overall_status"] = "waiting_for_human"
        patch["pending_human_actions"] = ["match_decision"]
    return patch


async def _node_logistics_optimization(state: OrchestrationGraphState) -> dict[str, Any]:
    raw: dict[str, Any] = {"donation_id": state["donation_id"]}
    if state.get("selected_ngo_profile_id"):
        raw["ngo_profile_id"] = state["selected_ngo_profile_id"]
    patch, _ = await _run_agent_step(state, "logistics_optimization", raw)
    return patch


async def _node_transportation_coordination(state: OrchestrationGraphState) -> dict[str, Any]:
    patch, res = await _run_agent_step(
        state, "transportation_coordination", {"donation_id": state["donation_id"]}
    )
    if patch.get("overall_status") == "failed":
        return patch

    out = res.get("output") or {}
    readiness = out.get("assignment_readiness")
    if readiness == "blocked":
        patch["overall_status"] = "blocked"
        patch["pending_human_actions"] = []
    elif readiness == "ready":
        patch["overall_status"] = "waiting_for_human"
        patch["pending_human_actions"] = ["transport_assignment"]
    return patch


async def _node_distribution_verification(state: OrchestrationGraphState) -> dict[str, Any]:
    db = state["db"]
    donation_uuid = uuid.UUID(state["donation_id"])
    donation = (await db.execute(select(Donation).where(Donation.id == donation_uuid))).scalar_one()

    patch, res = await _run_agent_step(
        state, "distribution_verification", {"donation_id": state["donation_id"]}
    )
    if patch.get("overall_status") == "failed":
        return patch

    out = res.get("output") or {}
    if out.get("delivery_confirmation_count", 0) == 0 and donation.status not in _COMPLETED_DONATION_STATUSES:
        patch["overall_status"] = "waiting_for_human"
        patch["pending_human_actions"] = ["delivery_confirmation"]
    elif donation.status not in _COMPLETED_DONATION_STATUSES:
        patch["overall_status"] = "waiting_for_human"
        patch["pending_human_actions"] = ["human_distribution_verification"]
    return patch


async def _node_impact_analytics(state: OrchestrationGraphState) -> dict[str, Any]:
    patch, _ = await _run_agent_step(
        state, "impact_analytics", {"donation_id": state["donation_id"]}
    )
    if patch.get("overall_status") == "failed":
        return patch

    patch["pending_human_actions"] = []
    patch["overall_status"] = "completed_with_warnings" if patch.get("warnings") else "completed"
    return patch


def _route_after_analysis(state: OrchestrationGraphState) -> str:
    if state.get("overall_status") in ("failed", "waiting_for_human", "blocked"):
        return END
    return "food_safety_compliance"


def _route_after_safety(state: OrchestrationGraphState) -> str:
    if state.get("overall_status") in ("failed", "waiting_for_human", "blocked"):
        return END
    return "ngo_matching"


def _route_after_matching(state: OrchestrationGraphState) -> str:
    if state.get("overall_status") in ("failed", "waiting_for_human", "blocked"):
        return END
    return "logistics_optimization"


def _route_after_logistics(state: OrchestrationGraphState) -> str:
    if state.get("overall_status") in ("failed", "waiting_for_human", "blocked"):
        return END
    return "transportation_coordination"


def _route_after_transport(state: OrchestrationGraphState) -> str:
    if state.get("overall_status") in ("failed", "waiting_for_human", "blocked"):
        return END
    return "distribution_verification"


def _route_after_verification(state: OrchestrationGraphState) -> str:
    if state.get("overall_status") in ("failed", "waiting_for_human", "blocked"):
        return END
    return "impact_analytics"


def build_orchestration_graph():
    """Compile the LangGraph StateGraph for the FoodLoop AI seven-agent workflow."""
    graph = StateGraph(OrchestrationGraphState)
    graph.add_node("surplus_food_analysis", _node_surplus_food_analysis)
    graph.add_node("food_safety_compliance", _node_food_safety_compliance)
    graph.add_node("ngo_matching", _node_ngo_matching)
    graph.add_node("logistics_optimization", _node_logistics_optimization)
    graph.add_node("transportation_coordination", _node_transportation_coordination)
    graph.add_node("distribution_verification", _node_distribution_verification)
    graph.add_node("impact_analytics", _node_impact_analytics)

    graph.add_edge(START, "surplus_food_analysis")
    graph.add_conditional_edges("surplus_food_analysis", _route_after_analysis)
    graph.add_conditional_edges("food_safety_compliance", _route_after_safety)
    graph.add_conditional_edges("ngo_matching", _route_after_matching)
    graph.add_conditional_edges("logistics_optimization", _route_after_logistics)
    graph.add_conditional_edges("transportation_coordination", _route_after_transport)
    graph.add_conditional_edges("distribution_verification", _route_after_verification)
    graph.add_edge("impact_analytics", END)
    return graph.compile()


compiled_orchestration_graph = build_orchestration_graph()
