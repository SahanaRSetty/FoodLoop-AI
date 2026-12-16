"""Permission-controlled FoodLoop AI MCP tool registry and schemas."""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import mcp.types as mcp_types
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.ngo_matching.agent import NgoMatchingAgent
from app.agents.base import AgentExecutionContext
from app.api.dependencies.auth import AuthenticatedUser
from app.core.errors import BadRequestError, ForbiddenError, NotFoundError
from app.database.models import (
    AuditEvent,
    DeliveryConfirmation,
    DistributionVerification,
    TransportAssignment,
)
from app.rag.knowledge_base.service import query_knowledge_base
from app.schemas.rag import RagQueryRequest
from app.services.donations import get_donation
from app.services.impact import get_impact_summary
from app.services.safety import list_safety_rules

_MCP_TOOL_TIMEOUT_S = 15.0


class DonationIdArg(BaseModel):
    donation_id: uuid.UUID


class EmptyArgs(BaseModel):
    pass


class SafetyGuidanceQueryArgs(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    jurisdiction: str | None = None
    top_k: int = Field(default=3, ge=1, le=10)


@dataclass(frozen=True)
class McpToolSpec:
    name: str
    description: str
    read_only: bool
    allowed_roles: tuple[str, ...] | None
    input_model: type[BaseModel]
    handler: Callable[[BaseModel, AsyncSession, AuthenticatedUser], Awaitable[dict[str, Any]]]

    def to_mcp_tool(self) -> mcp_types.Tool:
        return mcp_types.Tool(
            name=self.name,
            description=self.description,
            input_schema=self.input_model.model_json_schema(),
        )


async def _tool_get_donation_details(
    args: DonationIdArg, db: AsyncSession, current_user: AuthenticatedUser
) -> dict[str, Any]:
    donation = await get_donation(db, current_user, args.donation_id)
    return {
        "id": str(donation.id),
        "title": donation.title,
        "status": donation.status,
        "total_estimated_weight_kg": str(donation.total_estimated_weight_kg),
        "is_demo": donation.is_demo,
        "item_count": len(donation.items),
    }


async def _tool_get_food_safety_rules(
    args: EmptyArgs, db: AsyncSession, current_user: AuthenticatedUser
) -> dict[str, Any]:
    _ = args, current_user
    rules = await list_safety_rules(db)
    return {
        "count": len(rules),
        "rules": [
            {"id": str(r.id), "rule_code": r.rule_code, "title": r.title, "severity": r.severity}
            for r in rules
        ],
    }


async def _tool_retrieve_food_safety_guidance(
    args: SafetyGuidanceQueryArgs, db: AsyncSession, current_user: AuthenticatedUser
) -> dict[str, Any]:
    res = await query_knowledge_base(
        db,
        current_user,
        RagQueryRequest(query=args.query, jurisdiction=args.jurisdiction, top_k=args.top_k, use_llm=False),
    )
    return res.model_dump(mode="json")


async def _tool_find_eligible_ngos(
    args: DonationIdArg, db: AsyncSession, current_user: AuthenticatedUser
) -> dict[str, Any]:
    agent = NgoMatchingAgent()
    ctx = AgentExecutionContext(db=db, current_user=current_user, execution_id=uuid.uuid4())
    res = await agent.run({"donation_id": str(args.donation_id), "persist_request": False}, ctx)
    return res.output.model_dump(mode="json") if res.output else {}


async def _tool_get_transportation_status(
    args: DonationIdArg, db: AsyncSession, current_user: AuthenticatedUser
) -> dict[str, Any]:
    await get_donation(db, current_user, args.donation_id)
    rows = (
        await db.execute(select(TransportAssignment).where(TransportAssignment.donation_id == args.donation_id))
    ).scalars().all()
    return {
        "donation_id": str(args.donation_id),
        "assignments": [
            {
                "id": str(a.id),
                "execution_mode": a.execution_mode,
                "status": a.status,
                "label": "SIMULATION" if a.execution_mode == "simulation" else "LIVE",
            }
            for a in rows
        ],
    }


async def _tool_get_distribution_status(
    args: DonationIdArg, db: AsyncSession, current_user: AuthenticatedUser
) -> dict[str, Any]:
    await get_donation(db, current_user, args.donation_id)
    confs = (
        await db.execute(select(DeliveryConfirmation).where(DeliveryConfirmation.donation_id == args.donation_id))
    ).scalars().all()
    verifs = (
        await db.execute(
            select(DistributionVerification).where(DistributionVerification.donation_id == args.donation_id)
        )
    ).scalars().all()
    return {
        "donation_id": str(args.donation_id),
        "delivery_confirmations": len(confs),
        "verifications": [
            {
                "id": str(v.id),
                "status": v.status,
                "counts_toward_verified_metrics": v.counts_toward_verified_metrics,
            }
            for v in verifs
        ],
    }


async def _tool_get_impact_summary(
    args: EmptyArgs, db: AsyncSession, current_user: AuthenticatedUser
) -> dict[str, Any]:
    _ = args, current_user
    summary = await get_impact_summary(db)
    return summary.model_dump(mode="json")


class McpToolRegistry:
    """Controlled registry exposing read-only FoodLoop tools via MCP schemas and REST."""

    def __init__(self) -> None:
        specs = [
            McpToolSpec(
                name="get_donation_details",
                description="Retrieve authorised donation summary and item count.",
                read_only=True,
                allowed_roles=None,
                input_model=DonationIdArg,
                handler=_tool_get_donation_details,  # type: ignore[arg-type]
            ),
            McpToolSpec(
                name="get_food_safety_rules",
                description="Retrieve active configured food safety rules.",
                read_only=True,
                allowed_roles=None,
                input_model=EmptyArgs,
                handler=_tool_get_food_safety_rules,  # type: ignore[arg-type]
            ),
            McpToolSpec(
                name="retrieve_food_safety_guidance",
                description="Query the Food Safety RAG knowledge base with citations.",
                read_only=True,
                allowed_roles=None,
                input_model=SafetyGuidanceQueryArgs,
                handler=_tool_retrieve_food_safety_guidance,  # type: ignore[arg-type]
            ),
            McpToolSpec(
                name="find_eligible_ngos",
                description="Evaluate eligible verified NGOs for a donation (read-only).",
                read_only=True,
                allowed_roles=None,
                input_model=DonationIdArg,
                handler=_tool_find_eligible_ngos,  # type: ignore[arg-type]
            ),
            McpToolSpec(
                name="get_transportation_status",
                description="Retrieve transport assignment statuses and simulation labels.",
                read_only=True,
                allowed_roles=None,
                input_model=DonationIdArg,
                handler=_tool_get_transportation_status,  # type: ignore[arg-type]
            ),
            McpToolSpec(
                name="get_distribution_status",
                description="Retrieve delivery confirmation and distribution verification statuses.",
                read_only=True,
                allowed_roles=None,
                input_model=DonationIdArg,
                handler=_tool_get_distribution_status,  # type: ignore[arg-type]
            ),
            McpToolSpec(
                name="get_impact_summary",
                description="Retrieve separated verified, estimated, and simulated impact metrics.",
                read_only=True,
                allowed_roles=("admin", "operator", "human_reviewer", "verifier"),
                input_model=EmptyArgs,
                handler=_tool_get_impact_summary,  # type: ignore[arg-type]
            ),
        ]
        self._tools: dict[str, McpToolSpec] = {s.name: s for s in specs}

    def list_tools(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for spec in self._tools.values():
            mcp_tool = spec.to_mcp_tool()
            result.append(
                {
                    "name": mcp_tool.name,
                    "description": mcp_tool.description,
                    "read_only": spec.read_only,
                    "allowed_roles": list(spec.allowed_roles) if spec.allowed_roles else None,
                    "input_schema": mcp_tool.input_schema,
                }
            )
        return result

    async def execute_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        db: AsyncSession,
        current_user: AuthenticatedUser,
    ) -> dict[str, Any]:
        spec = self._tools.get(tool_name)
        if spec is None:
            raise NotFoundError(f"Unknown MCP tool '{tool_name}'", code="mcp_tool_not_found")

        if spec.allowed_roles is not None and not current_user.has_any_role(*spec.allowed_roles):
            raise ForbiddenError(
                f"MCP tool '{tool_name}' requires one of roles: {', '.join(spec.allowed_roles)}",
                code="mcp_permission_denied",
            )

        try:
            validated = spec.input_model.model_validate(arguments)
        except ValidationError as exc:
            raise BadRequestError(
                f"Invalid arguments for MCP tool '{tool_name}'",
                code="mcp_invalid_arguments",
                details=[{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()],
            ) from exc

        t0 = time.perf_counter()
        async with asyncio.timeout(_MCP_TOOL_TIMEOUT_S):
            output = await spec.handler(validated, db, current_user)
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        db.add(
            AuditEvent(
                entity_type="mcp_tool",
                entity_id=current_user.user.id,
                action="mcp_tool_executed",
                actor_type="user",
                actor_user_id=current_user.user.id,
                after_state={"tool_name": tool_name, "duration_ms": duration_ms},
            )
        )
        await db.commit()

        return {
            "tool_name": tool_name,
            "read_only": spec.read_only,
            "duration_ms": duration_ms,
            "result": output,
        }


mcp_tool_registry = McpToolRegistry()
