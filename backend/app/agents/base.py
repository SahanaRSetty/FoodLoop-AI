"""Base class and execution wrapper for all FoodLoop AI agents."""

from __future__ import annotations

import logging
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser
from app.core.config import get_settings
from app.core.errors import AppError
from app.agents.exceptions import AgentValidationError
from app.agents.schemas import (
    AgentExecutionResult,
    AgentMetadata,
    ExecutionMode,
    ExecutionStatus,
    ToolDefinition,
)

logger = logging.getLogger(__name__)

TInput = TypeVar("TInput", bound=BaseModel)
TOutput = TypeVar("TOutput", bound=BaseModel)


@dataclass(frozen=True)
class AgentExecutionContext:
    """Per-execution runtime context passed to agents."""

    db: AsyncSession
    current_user: AuthenticatedUser
    execution_id: uuid.UUID
    requested_mode: ExecutionMode = "deterministic"


class BaseAgent(ABC, Generic[TInput, TOutput]):
    """Abstract base class for deterministic and LLM-extensible FoodLoop AI agents."""

    agent_id: str
    name: str
    description: str
    responsibilities: list[str]
    tools: list[ToolDefinition]
    requires_human_approval: bool = False
    input_model: type[TInput]
    output_model: type[TOutput]

    def metadata(self) -> AgentMetadata:
        return AgentMetadata(
            agent_id=self.agent_id,
            name=self.name,
            description=self.description,
            responsibilities=list(self.responsibilities),
            tools=list(self.tools),
            supported_execution_modes=["deterministic", "llm_assisted"],
            requires_human_approval=self.requires_human_approval,
            input_schema=self.input_model.model_json_schema(),
            output_schema=self.output_model.model_json_schema(),
        )

    def check_permissions(self, ctx: AgentExecutionContext) -> None:
        """Override in subclasses to enforce role-specific agent execution permissions."""
        _ = ctx

    @abstractmethod
    async def execute(
        self, payload: TInput, ctx: AgentExecutionContext
    ) -> tuple[ExecutionStatus, TOutput, list[str], list[str]]:
        """Execute deterministic domain logic.

        Returns: (status, output_model, tools_invoked, warnings)
        """

    async def run(
        self, raw_input: dict[str, Any], ctx: AgentExecutionContext
    ) -> AgentExecutionResult[TOutput]:
        started_at = datetime.now(timezone.utc)
        t0 = time.perf_counter()

        self.check_permissions(ctx)

        try:
            validated_input = self.input_model.model_validate(raw_input)
        except ValidationError as exc:
            raise AgentValidationError(
                f"Invalid input for agent '{self.agent_id}'",
                details=[{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()],
            ) from exc

        settings = get_settings()
        # Deterministic-only boundary: never claim LLM was used when LLM is unavailable or deterministic requested.
        actual_mode: ExecutionMode = (
            "llm_assisted"
            if (ctx.requested_mode == "llm_assisted" and settings.llm_available)
            else "deterministic"
        )
        llm_used = False

        warnings: list[str] = []
        if ctx.requested_mode == "llm_assisted" and not settings.llm_available:
            warnings.append(
                "LLM is unavailable (disabled or ANTHROPIC_API_KEY empty); executed in deterministic mode."
            )

        try:
            status, output, tools_invoked, exec_warnings = await self.execute(validated_input, ctx)
            warnings.extend(exec_warnings)
            completed_at = datetime.now(timezone.utc)
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            logger.info(
                "Agent %s finished execution=%s status=%s mode=%s duration_ms=%.2f",
                self.agent_id,
                ctx.execution_id,
                status,
                actual_mode,
                duration_ms,
            )
            return AgentExecutionResult[TOutput](
                execution_id=ctx.execution_id,
                agent_id=self.agent_id,
                agent_name=self.name,
                status=status,
                execution_mode=actual_mode,
                llm_used=llm_used,
                executed_by_user_id=ctx.current_user.user.id,
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
                tools_invoked=tools_invoked,
                output=output,
                warnings=warnings,
            )
        except AppError:
            raise
        except Exception as exc:
            logger.exception("Unhandled failure in agent %s execution=%s", self.agent_id, ctx.execution_id)
            completed_at = datetime.now(timezone.utc)
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return AgentExecutionResult[TOutput](
                execution_id=ctx.execution_id,
                agent_id=self.agent_id,
                agent_name=self.name,
                status="failed",
                execution_mode=actual_mode,
                llm_used=False,
                executed_by_user_id=ctx.current_user.user.id,
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
                tools_invoked=[],
                output=None,
                warnings=warnings,
                error="Agent execution failed due to an internal error",
            )
