"""Aggregates all v1 API routers. New routers are registered here in later phases."""

from fastapi import APIRouter

from app.api.routes import (
    admin,
    agents,
    attachments,
    audit,
    auth,
    bookings,
    donations,
    exceptions,
    gps,
    health,
    impact,
    logistics,
    matching,
    mcp,
    ngos,
    notifications,
    orchestration,
    organisations,
    rag,
    safety,
    system,
    users,
    verification,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(organisations.router)
api_router.include_router(donations.router)
api_router.include_router(safety.router)
api_router.include_router(ngos.router)
api_router.include_router(matching.router)
api_router.include_router(logistics.router)
api_router.include_router(verification.router)
api_router.include_router(impact.router)
api_router.include_router(audit.router)
api_router.include_router(agents.router)
api_router.include_router(orchestration.router)
api_router.include_router(rag.router)
api_router.include_router(mcp.router)
api_router.include_router(exceptions.router)
api_router.include_router(notifications.router)
api_router.include_router(attachments.router)
api_router.include_router(admin.router)
api_router.include_router(gps.router)
api_router.include_router(bookings.router)