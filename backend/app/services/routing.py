"""Route optimization and multi-stop pickup/delivery planning service (Phase 11)."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser
from app.core.config import get_settings
from app.core.errors import BadRequestError, NotFoundError
from app.core.redis import create_redis_client
from app.database.models import (
    Donation,
    Location,
    NgoProfile,
    PickupPlan,
    TransportAssignment,
    TransportPartner,
    Vehicle,
)
from app.schemas.routing import (
    RouteAlternative,
    RouteOptimizeRequest,
    RouteRecommendationResponse,
    RouteStop,
)
from app.services.donations import get_donation
from app.services.matching import _haversine_km

logger = logging.getLogger(__name__)

_ROUTE_KEY_PREFIX = "route:rec:"
_local_route_store: dict[str, str] = {}


class RoutingProvider(Protocol):
    provider_name: str
    is_road_distance: bool

    async def estimate_leg(
        self, lat1: float, lon1: float, lat2: float, lon2: float
    ) -> tuple[float, int]:
        """Return (distance_km, duration_min) between two coordinates."""


class HaversineFallbackProvider:
    """Deterministic geodesic fallback using configured detour factor & average speed."""

    provider_name = "haversine_fallback"
    is_road_distance = False

    def __init__(self, detour_factor: float, avg_speed_kmh: float) -> None:
        self._detour = detour_factor
        self._speed = avg_speed_kmh

    async def estimate_leg(
        self, lat1: float, lon1: float, lat2: float, lon2: float
    ) -> tuple[float, int]:
        straight = _haversine_km(lat1, lon1, lat2, lon2)
        dist_km = round(straight * self._detour, 2)
        dur_min = max(1, int(round((dist_km / max(self._speed, 1.0)) * 60)))
        return dist_km, dur_min


class OSRMProvider:
    """OSRM HTTP routing provider with automatic fallback on timeout or error."""

    provider_name = "osrm"
    is_road_distance = True

    def __init__(self, base_url: str, timeout_s: float) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s

    async def estimate_leg(
        self, lat1: float, lon1: float, lat2: float, lon2: float
    ) -> tuple[float, int]:
        url = f"{self._base_url}/route/v1/driving/{lon1},{lat1};{lon2},{lat2}?overview=false"
        async with httpx.AsyncClient(timeout=self._timeout_s) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
            route = data["routes"][0]
            dist_km = round(float(route["distance"]) / 1000.0, 2)
            dur_min = max(1, int(round(float(route["duration"]) / 60.0)))
            return dist_km, dur_min


def _validate_coordinates(loc: Location) -> None:
    lat = float(loc.latitude)
    lon = float(loc.longitude)
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0) or (lat == 0.0 and lon == 0.0):
        raise BadRequestError(
            f"Location '{loc.label}' has invalid geographical coordinates ({lat}, {lon})",
            code="invalid_coordinates",
        )


def _order_stops_nearest_neighbor(stops: list[RouteStop]) -> list[RouteStop]:
    if len(stops) <= 1:
        return [s.model_copy(update={"stop_order": i}) for i, s in enumerate(stops, start=1)]
    remaining = list(stops)
    ordered = [remaining.pop(0)]
    while remaining:
        last = ordered[-1]
        nearest_idx = min(
            range(len(remaining)),
            key=lambda i: _haversine_km(
                float(last.latitude),
                float(last.longitude),
                float(remaining[i].latitude),
                float(remaining[i].longitude),
            ),
        )
        ordered.append(remaining.pop(nearest_idx))
    return [s.model_copy(update={"stop_order": i}) for i, s in enumerate(ordered, start=1)]


async def _compute_route_metrics(
    stops: list[RouteStop],
    provider: RoutingProvider,
) -> tuple[Decimal, int]:
    total_km = 0.0
    total_min = 0
    for a, b in zip(stops, stops[1:]):
        km, mins = await provider.estimate_leg(
            float(a.latitude), float(a.longitude), float(b.latitude), float(b.longitude)
        )
        total_km += km
        total_min += mins
    return Decimal(str(round(total_km, 2))), total_min


async def optimize_route(
    db: AsyncSession,
    current: AuthenticatedUser,
    payload: RouteOptimizeRequest,
) -> RouteRecommendationResponse:
    settings = get_settings()
    fallback = HaversineFallbackProvider(settings.routing_detour_factor, settings.routing_avg_speed_kmh)
    provider: RoutingProvider = fallback
    warnings: list[str] = []
    infeasible: list[str] = []

    if payload.use_external_routing and settings.routing_provider == "osrm":
        provider = OSRMProvider(settings.osrm_base_url, settings.routing_timeout_s)

    donations: list[Donation] = []
    pickup_stops: list[RouteStop] = []
    total_weight = Decimal("0.00")
    storages: set[str] = set()
    now = datetime.now(timezone.utc)

    for did in payload.donation_ids:
        don = await get_donation(db, current, did)
        donations.append(don)
        total_weight += don.total_estimated_weight_kg
        for item in don.items:
            storages.add(item.storage_requirement)

        if don.expires_at and don.expires_at <= now:
            infeasible.append(f"Donation '{don.title}' ({don.id}) is already expired.")
        if don.pickup_window_end <= now:
            warnings.append(f"Donation '{don.title}' pickup window has already elapsed.")

        existing_plan = (
            await db.execute(
                select(PickupPlan).where(
                    PickupPlan.donation_id == don.id,
                    PickupPlan.status.in_(("scheduled", "active")),
                )
            )
        ).scalar_one_or_none()
        if existing_plan is not None:
            warnings.append(f"Donation '{don.title}' already has an active/scheduled pickup plan ({existing_plan.id}).")

        loc = (await db.execute(select(Location).where(Location.id == don.pickup_location_id))).scalar_one()
        _validate_coordinates(loc)
        pickup_stops.append(
            RouteStop(
                stop_order=len(pickup_stops) + 1,
                stop_type="pickup",
                location_id=loc.id,
                label=loc.label,
                city=loc.city,
                latitude=loc.latitude,
                longitude=loc.longitude,
                donation_id=don.id,
                window_start=don.pickup_window_start,
                window_end=don.pickup_window_end,
            )
        )

    dropoff_stops: list[RouteStop] = []
    for nid in payload.ngo_profile_ids:
        ngo = (await db.execute(select(NgoProfile).where(NgoProfile.id == nid))).scalar_one_or_none()
        if ngo is None:
            raise NotFoundError(f"NGO profile '{nid}' not found")
        if ngo.primary_location_id is None:
            infeasible.append(f"NGO '{nid}' has no primary_location_id configured.")
            continue
        loc = (await db.execute(select(Location).where(Location.id == ngo.primary_location_id))).scalar_one()
        _validate_coordinates(loc)
        dropoff_stops.append(
            RouteStop(
                stop_order=len(dropoff_stops) + 1,
                stop_type="dropoff",
                location_id=loc.id,
                label=loc.label,
                city=loc.city,
                latitude=loc.latitude,
                longitude=loc.longitude,
                ngo_profile_id=ngo.id,
            )
        )

    if not dropoff_stops:
        warnings.append("No drop-off NGO locations provided; route includes pickup stops only.")

    # Vehicle capacity, storage compatibility, and conflict checks
    assigned_vehicle_id: uuid.UUID | None = None
    cap_util_pct: Decimal | None = None
    needs_cold = any(s in ("chilled", "frozen") for s in storages)

    if payload.vehicle_id is not None:
        vehicle = (await db.execute(select(Vehicle).where(Vehicle.id == payload.vehicle_id))).scalar_one_or_none()
        if vehicle is None:
            raise NotFoundError("Vehicle not found")
        assigned_vehicle_id = vehicle.id
        partner = (
            await db.execute(select(TransportPartner).where(TransportPartner.id == vehicle.partner_id))
        ).scalar_one()
        if settings.transport_mode == "simulation" and not partner.is_demo:
            infeasible.append("Selected vehicle belongs to a live partner while TRANSPORT_MODE=simulation.")
        if not vehicle.is_active:
            infeasible.append("Selected vehicle is inactive.")
        if vehicle.max_payload_kg < total_weight:
            infeasible.append(
                f"Vehicle max_payload_kg ({vehicle.max_payload_kg} kg) is less than total weight ({total_weight} kg)."
            )
        if needs_cold and not vehicle.is_refrigerated:
            infeasible.append("Chilled/frozen items require a refrigerated vehicle.")
        if vehicle.max_payload_kg > 0:
            cap_util_pct = ((total_weight / vehicle.max_payload_kg) * Decimal("100")).quantize(Decimal("0.01"))

        active_assign = (
            await db.execute(
                select(TransportAssignment).where(
                    TransportAssignment.vehicle_id == vehicle.id,
                    TransportAssignment.status.in_(("offered", "accepted", "en_route_pickup", "picked_up", "in_transit")),
                )
            )
        ).scalars().first()
        if active_assign is not None:
            warnings.append(f"Vehicle already has an active assignment ({active_assign.id}).")

    # Order pickups first, then dropoffs (respecting pickup-before-delivery invariant)
    ordered_pickups = _order_stops_nearest_neighbor(pickup_stops)
    ordered_dropoffs = _order_stops_nearest_neighbor(dropoff_stops)
    ordered_all = [
        s.model_copy(update={"stop_order": i})
        for i, s in enumerate([*ordered_pickups, *ordered_dropoffs], start=1)
    ]

    # Compute distance/duration using selected provider, falling back cleanly on error
    used_provider_name = provider.provider_name
    is_road = provider.is_road_distance
    try:
        est_km, est_min = await _compute_route_metrics(ordered_all, provider)
    except Exception as exc:
        logger.warning("External routing provider failed (%s); falling back to haversine", type(exc).__name__)
        warnings.append("External routing provider unavailable; used deterministic Haversine estimate.")
        used_provider_name = fallback.provider_name
        is_road = False
        est_km, est_min = await _compute_route_metrics(ordered_all, fallback)

    if not is_road:
        warnings.append(
            "Estimated distance uses straight-line Haversine with detour factor (not real road distance or live traffic)."
        )

    alternatives: list[RouteAlternative] = []
    if len(ordered_pickups) > 1:
        rev_pickups = list(reversed(ordered_pickups))
        alt_stops = [
            s.model_copy(update={"stop_order": i})
            for i, s in enumerate([*rev_pickups, *ordered_dropoffs], start=1)
        ]
        alt_km, alt_min = await _compute_route_metrics(alt_stops, fallback)
        alternatives.append(
            RouteAlternative(
                label="Reverse pickup sequence (deterministic estimate)",
                ordered_stops=alt_stops,
                estimated_distance_km=alt_km,
                estimated_duration_min=alt_min,
            )
        )

    if infeasible:
        route_status = "infeasible"
    elif warnings:
        route_status = "feasible_with_warnings"
    else:
        route_status = "feasible"

    rec = RouteRecommendationResponse(
        route_id=uuid.uuid4(),
        route_status=route_status,  # type: ignore[arg-type]
        execution_mode=settings.transport_mode,
        simulation_label="SIMULATION" if settings.transport_mode == "simulation" else "LIVE",
        ordered_stops=ordered_all,
        pickup_locations=ordered_pickups,
        dropoff_locations=ordered_dropoffs,
        estimated_distance_km=est_km,
        estimated_duration_min=est_min,
        is_road_distance=is_road,
        assigned_vehicle_id=assigned_vehicle_id,
        capacity_utilization_pct=cap_util_pct,
        storage_requirements=sorted(storages),
        warnings=warnings,
        infeasibility_reasons=infeasible,
        alternatives=alternatives,
        routing_provider=used_provider_name,
        generated_at=now,
    )
    await _store_route_recommendation(rec)
    return rec


async def _store_route_recommendation(rec: RouteRecommendationResponse) -> None:
    settings = get_settings()
    key = f"{_ROUTE_KEY_PREFIX}{rec.route_id}"
    serialized = rec.model_dump_json()
    _local_route_store[key] = serialized

    client = create_redis_client()
    try:
        await client.setex(key, settings.route_cache_ttl_s or 3600, serialized)
    except Exception:
        logger.debug("Redis unavailable while storing route recommendation")
    finally:
        await client.aclose()


async def get_route_recommendation(route_id: uuid.UUID) -> RouteRecommendationResponse:
    key = f"{_ROUTE_KEY_PREFIX}{route_id}"
    raw = _local_route_store.get(key)
    if raw is None:
        client = create_redis_client()
        try:
            raw = await client.get(key)
        except Exception:
            raw = None
        finally:
            await client.aclose()
    if raw is None:
        raise NotFoundError(f"Route recommendation '{route_id}' not found")
    return RouteRecommendationResponse.model_validate(json.loads(raw))
