"""Redis-backed orchestration service for starting, retrieving, resuming, and cancelling workflows."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator.graph import compiled_orchestration_graph
from app.agents.orchestrator.state import (
    OrchestrationGraphState,
    OrchestrationResult,
    OrchestrationResumeRequest,
    OrchestrationStartRequest,
)
from app.api.dependencies.auth import AuthenticatedUser
from app.core.config import get_settings
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.redis import create_redis_client
from app.database.models import AuditEvent
from app.services.donations import get_donation
from app.services.notifications import (
    create_notifications_for_users,
    dispatch_notification_emails,
    notify_role_holders,
)

logger = logging.getLogger(__name__)

_ORCH_KEY_PREFIX = "orch:state:"
_local_orch_store: dict[str, str] = {}


async def _save_orchestration(result: OrchestrationResult) -> None:
    settings = get_settings()
    key = f"{_ORCH_KEY_PREFIX}{result.workflow_id}"
    serialized = result.model_dump_json()
    _local_orch_store[key] = serialized

    client = create_redis_client()
    try:
        await client.setex(key, settings.orchestration_state_ttl_s, serialized)
    except Exception:
        logger.debug("Redis unavailable while saving orchestration state")
    finally:
        await client.aclose()


async def _load_orchestration(workflow_id: uuid.UUID) -> OrchestrationResult:
    key = f"{_ORCH_KEY_PREFIX}{workflow_id}"
    raw: str | None = _local_orch_store.get(key)
    if raw is None:
        client = create_redis_client()
        try:
            raw = await client.get(key)
        except Exception:
            raw = None
        finally:
            await client.aclose()

    if raw is None:
        raise NotFoundError(f"Orchestration workflow '{workflow_id}' not found")
    return OrchestrationResult.model_validate(json.loads(raw))


async def start_orchestration(
    db: AsyncSession,
    current_user: AuthenticatedUser,
    payload: OrchestrationStartRequest,
) -> OrchestrationResult:
    donation = await get_donation(db, current_user, payload.donation_id)
    workflow_id = uuid.uuid4()
    started_at = datetime.now(timezone.utc)

    db.add(
        AuditEvent(
            entity_type="orchestration",
            entity_id=workflow_id,
            action="orchestration_started",
            actor_type="user",
            actor_user_id=current_user.user.id,
            after_state={"donation_id": str(donation.id), "execution_mode": payload.execution_mode},
        )
    )
    await db.flush()

    initial_state: OrchestrationGraphState = {
        "workflow_id": str(workflow_id),
        "donation_id": str(donation.id),
        "donation_status": donation.status,
        "execution_mode": payload.execution_mode,
        "stop_on_donor_clarification": payload.stop_on_donor_clarification,
        "persist_safety_assessment": payload.persist_safety_assessment,
        "persist_matching_request": payload.persist_matching_request,
        "current_stage": "started",
        "overall_status": "running",
        "agent_results": {},
        "pending_human_actions": [],
        "warnings": [],
        "errors": [],
        "db": db,
        "current_user": current_user,
    }
    final_state = await compiled_orchestration_graph.ainvoke(initial_state)

    if final_state.get("pending_human_actions"):
        db.add(
            AuditEvent(
                entity_type="orchestration",
                entity_id=workflow_id,
                action="human_approval_requested",
                actor_type="user",
                actor_user_id=current_user.user.id,
                after_state={"pending_human_actions": final_state["pending_human_actions"]},
            )
        )
    overall = final_state.get("overall_status", "completed")
    notif_ids: list[uuid.UUID] = []
    if overall == "awaiting_human_review":
        notif_ids = await notify_role_holders(
            db,
            role_names=("human_reviewer", "verifier"),
            organisation_id=donation.donor_organisation_id,
            notification_type="orchestration_human_review_required",
            category="ai_agents",
            title=f"AI workflow requires human review: {donation.title}",
            message=f"Orchestration workflow for '{donation.title}' paused for mandatory human review.",
            event_key=f"orchestration:{workflow_id}:awaiting_human_review",
            related_entity_type="orchestration",
            related_entity_id=workflow_id,
            action_url="/agents",
            metadata={"donation_id": str(donation.id), "workflow_id": str(workflow_id)},
        )
    elif overall in ("completed", "completed_with_warnings", "failed"):
        notif_ids = await create_notifications_for_users(
            db,
            recipient_user_ids=[current_user.user.id],
            organisation_id=donation.donor_organisation_id,
            notification_type=f"orchestration_{overall}",
            category="ai_agents",
            title=f"AI workflow {overall.replace('_', ' ')}: {donation.title}",
            message=f"Orchestration workflow for '{donation.title}' finished with status '{overall}'.",
            event_key=f"orchestration:{workflow_id}:{overall}",
            related_entity_type="orchestration",
            related_entity_id=workflow_id,
            action_url="/agents",
            metadata={"donation_id": str(donation.id), "workflow_id": str(workflow_id)},
        )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)

    now = datetime.now(timezone.utc)
    result = OrchestrationResult(
        workflow_id=workflow_id,
        donation_id=donation.id,
        initiated_by_user_id=current_user.user.id,
        current_stage=final_state.get("current_stage", "surplus_food_analysis"),
        overall_status=overall,
        execution_mode=payload.execution_mode,
        agent_results=final_state.get("agent_results", {}),
        pending_human_actions=final_state.get("pending_human_actions", []),
        warnings=final_state.get("warnings", []),
        errors=final_state.get("errors", []),
        started_at=started_at,
        updated_at=now,
        completed_at=now if overall in ("completed", "completed_with_warnings", "blocked", "failed") else None,
    )
    await _save_orchestration(result)
    return result


async def get_orchestration(
    db: AsyncSession, current_user: AuthenticatedUser, workflow_id: uuid.UUID
) -> OrchestrationResult:
    result = await _load_orchestration(workflow_id)
    await get_donation(db, current_user, result.donation_id)
    return result


async def resume_orchestration(
    db: AsyncSession,
    current_user: AuthenticatedUser,
    workflow_id: uuid.UUID,
    payload: OrchestrationResumeRequest,
) -> OrchestrationResult:
    prev = await get_orchestration(db, current_user, workflow_id)
    if prev.overall_status == "cancelled":
        raise ConflictError("Cancelled orchestration workflow cannot be resumed")
    if prev.overall_status in ("completed", "completed_with_warnings"):
        return prev

    donation = await get_donation(db, current_user, prev.donation_id)
    mode = payload.execution_mode or prev.execution_mode

    db.add(
        AuditEvent(
            entity_type="orchestration",
            entity_id=workflow_id,
            action="workflow_resumed",
            actor_type="user",
            actor_user_id=current_user.user.id,
            reason=payload.note,
            after_state={"donation_id": str(donation.id), "previous_status": prev.overall_status},
        )
    )
    await db.flush()

    state: OrchestrationGraphState = {
        "workflow_id": str(workflow_id),
        "donation_id": str(donation.id),
        "donation_status": donation.status,
        "execution_mode": mode,
        "stop_on_donor_clarification": False,
        "persist_safety_assessment": False,
        "persist_matching_request": False,
        "current_stage": "resumed",
        "overall_status": "running",
        "agent_results": {},
        "pending_human_actions": [],
        "warnings": [],
        "errors": [],
        "db": db,
        "current_user": current_user,
    }
    final_state = await compiled_orchestration_graph.ainvoke(state)
    overall = final_state.get("overall_status", "completed")
    notif_ids: list[uuid.UUID] = []
    if overall == "awaiting_human_review":
        notif_ids = await notify_role_holders(
            db,
            role_names=("human_reviewer", "verifier"),
            organisation_id=donation.donor_organisation_id,
            notification_type="orchestration_human_review_required",
            category="ai_agents",
            title=f"AI workflow requires human review: {donation.title}",
            message=f"Orchestration workflow for '{donation.title}' paused for mandatory human review.",
            event_key=f"orchestration:{workflow_id}:awaiting_human_review",
            related_entity_type="orchestration",
            related_entity_id=workflow_id,
            action_url="/agents",
            metadata={"donation_id": str(donation.id), "workflow_id": str(workflow_id)},
        )
    elif overall in ("completed", "completed_with_warnings", "failed"):
        notif_ids = await create_notifications_for_users(
            db,
            recipient_user_ids=[current_user.user.id],
            organisation_id=donation.donor_organisation_id,
            notification_type=f"orchestration_{overall}",
            category="ai_agents",
            title=f"AI workflow {overall.replace('_', ' ')}: {donation.title}",
            message=f"Orchestration workflow for '{donation.title}' finished with status '{overall}'.",
            event_key=f"orchestration:{workflow_id}:{overall}",
            related_entity_type="orchestration",
            related_entity_id=workflow_id,
            action_url="/agents",
            metadata={"donation_id": str(donation.id), "workflow_id": str(workflow_id)},
        )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)

    now = datetime.now(timezone.utc)
    updated = OrchestrationResult(
        workflow_id=workflow_id,
        donation_id=donation.id,
        initiated_by_user_id=prev.initiated_by_user_id,
        current_stage=final_state.get("current_stage", prev.current_stage),
        overall_status=overall,
        execution_mode=mode,
        agent_results=final_state.get("agent_results", {}),
        pending_human_actions=final_state.get("pending_human_actions", []),
        warnings=final_state.get("warnings", []),
        errors=final_state.get("errors", []),
        started_at=prev.started_at,
        updated_at=now,
        completed_at=now if overall in ("completed", "completed_with_warnings", "blocked", "failed") else None,
    )
    await _save_orchestration(updated)
    return updated


async def cancel_orchestration(
    db: AsyncSession, current_user: AuthenticatedUser, workflow_id: uuid.UUID
) -> OrchestrationResult:
    prev = await get_orchestration(db, current_user, workflow_id)
    if (
        not current_user.has_any_role("admin", "operator")
        and prev.initiated_by_user_id != current_user.user.id
    ):
        raise ForbiddenError("Only the initiator or an admin/operator can cancel this workflow")

    db.add(
        AuditEvent(
            entity_type="orchestration",
            entity_id=workflow_id,
            action="workflow_terminated",
            actor_type="user",
            actor_user_id=current_user.user.id,
            after_state={"overall_status": "cancelled"},
        )
    )
    await db.commit()

    now = datetime.now(timezone.utc)
    cancelled = prev.model_copy(
        update={
            "overall_status": "cancelled",
            "pending_human_actions": [],
            "updated_at": now,
            "completed_at": now,
        }
    )
    await _save_orchestration(cancelled)
    return cancelled
