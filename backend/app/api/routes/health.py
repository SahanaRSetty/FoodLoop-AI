"""Liveness and readiness endpoints."""

from fastapi import APIRouter, Response

from app import __version__
from app.core.config import get_settings
from app.schemas.health import LivenessResponse, ReadinessResponse
from app.services.health import check_all

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=LivenessResponse, summary="Liveness: the process is up")
async def liveness() -> LivenessResponse:
    """Does not touch any dependency, so it stays cheap and always answers if the app runs."""
    return LivenessResponse(status="ok", app=get_settings().app_name, version=__version__)


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
    summary="Readiness: dependencies are reachable",
)
async def readiness(response: Response) -> ReadinessResponse:
    components = await check_all()
    ready = all(component.status == "ok" for component in components)
    if not ready:
        response.status_code = 503
    return ReadinessResponse(status="ready" if ready else "not_ready", components=components)