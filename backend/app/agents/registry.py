"""Central registry and execution store for all seven FoodLoop AI agents."""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentExecutionContext, BaseAgent
from app.agents.distribution_verification import DistributionVerificationAgent
from app.agents.exceptions import AgentNotFoundError
from app.agents.food_safety_compliance import FoodSafetyComplianceAgent
from app.agents.impact_analytics import ImpactAnalyticsAgent
from app.agents.logistics_optimization import LogisticsOptimizationAgent
from app.agents.ngo_matching import NgoMatchingAgent
from app.agents.schemas import AgentExecutionResult, AgentMetadata, ExecutionMode
from app.agents.surplus_food_analysis import SurplusFoodAnalysisAgent
from app.agents.transportation_coordination import TransportationCoordinationAgent
from app.api.dependencies.auth import AuthenticatedUser
from app.core.errors import ForbiddenError
from app.core.redis import create_redis_client

logger = logging.getLogger(__name__)

_EXECUTION_KEY_PREFIX = "agent:exec:"
_EXECUTION_TTL_S = 86400
_local_execution_store: dict[str, str] = {}


class AgentRegistry:
    """Registry holding the seven specialised FoodLoop AI agents."""

    def __init__(self) -> None:
        agents: list[BaseAgent[Any, Any]] = [
            SurplusFoodAnalysisAgent(),
            FoodSafetyComplianceAgent(),
            NgoMatchingAgent(),
            LogisticsOptimizationAgent(),
            TransportationCoordinationAgent(),
            DistributionVerificationAgent(),
            ImpactAnalyticsAgent(),
        ]
        self._agents: dict[str, BaseAgent[Any, Any]] = {a.agent_id: a for a in agents}

    def list_metadata(self) -> list[AgentMetadata]:
        return [agent.metadata() for agent in self._agents.values()]

    def get(self, agent_id: str) -> BaseAgent[Any, Any]:
        agent = self._agents.get(agent_id)
        if agent is None:
            raise AgentNotFoundError(f"Unknown agent '{agent_id}'")
        return agent

    async def execute(
        self,
        agent_id: str,
        *,
        raw_input: dict[str, Any],
        execution_mode: ExecutionMode,
        db: AsyncSession,
        current_user: AuthenticatedUser,
    ) -> AgentExecutionResult[Any]:
        agent = self.get(agent_id)
        execution_id = uuid.uuid4()
        ctx = AgentExecutionContext(
            db=db,
            current_user=current_user,
            execution_id=execution_id,
            requested_mode=execution_mode,
        )
        result = await agent.run(raw_input, ctx)
        await _store_execution_result(result)
        return result


agent_registry = AgentRegistry()


async def _store_execution_result(result: AgentExecutionResult[Any]) -> None:
    serialized = result.model_dump_json()
    key = f"{_EXECUTION_KEY_PREFIX}{result.execution_id}"
    _local_execution_store[key] = serialized

    client = create_redis_client()
    try:
        await client.setex(key, _EXECUTION_TTL_S, serialized)
    except Exception:
        logger.debug("Redis unavailable while storing agent execution result")
    finally:
        await client.aclose()


async def get_execution_result(
    execution_id: uuid.UUID, current_user: AuthenticatedUser
) -> AgentExecutionResult[Any]:
    key = f"{_EXECUTION_KEY_PREFIX}{execution_id}"
    raw: str | None = _local_execution_store.get(key)
    if raw is None:
        client = create_redis_client()
        try:
            raw = await client.get(key)
        except Exception:
            raw = None
        finally:
            await client.aclose()

    if raw is None:
        raise AgentNotFoundError(f"Agent execution '{execution_id}' not found")

    data = json.loads(raw)
    if (
        not current_user.has_any_role("admin", "operator")
        and str(data.get("executed_by_user_id")) != str(current_user.user.id)
    ):
        raise ForbiddenError("You do not have access to this agent execution record")
    return AgentExecutionResult.model_validate(data)
