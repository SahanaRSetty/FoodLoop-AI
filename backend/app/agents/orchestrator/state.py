"""Typed LangGraph orchestration state and API request/response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field

from app.agents.schemas import ExecutionMode

OrchestrationOverallStatus = Literal[
    "running",
    "completed",
    "completed_with_warnings",
    "waiting_for_human",
    "blocked",
    "failed",
    "cancelled",
]


class OrchestrationStartRequest(BaseModel):
    donation_id: uuid.UUID
    execution_mode: ExecutionMode = "deterministic"
    stop_on_donor_clarification: bool = False
    persist_safety_assessment: bool = False
    persist_matching_request: bool = False


class OrchestrationResumeRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)
    execution_mode: ExecutionMode | None = None


class OrchestrationResult(BaseModel):
    workflow_id: uuid.UUID
    donation_id: uuid.UUID
    initiated_by_user_id: uuid.UUID
    current_stage: str
    overall_status: OrchestrationOverallStatus
    execution_mode: ExecutionMode
    agent_results: dict[str, Any] = Field(default_factory=dict)
    pending_human_actions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    started_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class OrchestrationGraphState(TypedDict, total=False):
    workflow_id: str
    donation_id: str
    donation_status: str
    execution_mode: ExecutionMode
    stop_on_donor_clarification: bool
    persist_safety_assessment: bool
    persist_matching_request: bool
    selected_ngo_profile_id: str | None
    current_stage: str
    overall_status: OrchestrationOverallStatus
    agent_results: dict[str, Any]
    pending_human_actions: list[str]
    warnings: list[str]
    errors: list[str]
    cancelled: bool
    db: Any
    current_user: Any
