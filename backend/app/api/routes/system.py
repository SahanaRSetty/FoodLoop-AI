"""Non-secret runtime information for the frontend."""

from fastapi import APIRouter

from app import __version__
from app.core.config import get_settings
from app.schemas.health import SystemInfo

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/info", response_model=SystemInfo, summary="Runtime mode flags (no secrets)")
async def system_info() -> SystemInfo:
    settings = get_settings()
    return SystemInfo(
        app_name=settings.app_name,
        version=__version__,
        environment=settings.app_env,
        transport_mode=settings.transport_mode,
        allow_demo_data=settings.allow_demo_data,
        llm_mode="llm" if settings.llm_available else "deterministic_only",
        routing_provider=settings.routing_provider,
    )