"""Response models for health and system endpoints."""

from typing import Literal

from pydantic import BaseModel, Field


class ComponentHealth(BaseModel):
    name: str
    status: Literal["ok", "error"]
    latency_ms: float | None = None
    detail: dict[str, str] = Field(default_factory=dict)
    error: str | None = None


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
    app: str
    version: str


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    components: list[ComponentHealth]


class SystemInfo(BaseModel):
    """Non-secret runtime flags. The frontend uses these for mode banners
    (for example, the SIMULATION banner)."""

    app_name: str
    version: str
    environment: Literal["development", "test", "production"]
    transport_mode: Literal["simulation", "live"]
    allow_demo_data: bool
    llm_mode: Literal["llm", "deterministic_only"]
    routing_provider: Literal["osrm", "haversine"]