"""Service layer for explainable NGO matching and match decisions."""

from __future__ import annotations

import math
import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies.auth import AuthenticatedUser
from app.core.errors import ConflictError, NotFoundError
from app.database.actor import set_db_actor
from app.database.models import (
    AuditEvent,
    Donation,
    Location,
    MatchDecision,
    MatchingCandidate,
    MatchingRequest,
    NgoAcceptedCategory,
    NgoAvailability,
    NgoCapacity,
    NgoProfile,
    NgoServiceArea,
)
from app.schemas.matching import MatchDecisionCreate, MatchingRequestCreate
from app.services.donations import get_donation


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


async def create_matching_request(
    db: AsyncSession, current: AuthenticatedUser, payload: MatchingRequestCreate
) -> MatchingRequest:
    donation = await get_donation(db, current, payload.donation_id)
    if donation.status not in ("approved", "matching"):
        raise ConflictError(
            f"Donation must be 'approved' or 'matching' to generate NGO matches (currently '{donation.status}')"
        )

    pickup_loc = (
        await db.execute(select(Location).where(Location.id == donation.pickup_location_id))
    ).scalar_one()

    if donation.status == "approved":
        await set_db_actor(
            db,
            actor_type="user",
            actor_user_id=current.user.id,
            reason="Started NGO matching",
        )
        donation.status = "matching"

    req = MatchingRequest(
        donation_id=donation.id,
        requested_by_user_id=current.user.id,
        status="in_progress",
        criteria=payload.criteria,
    )
    db.add(req)
    await db.flush()

    item_categories = {item.food_category_id for item in donation.items}
    item_storages = {item.storage_requirement for item in donation.items}
    pickup_dow = donation.pickup_window_start.weekday()
    pickup_date = donation.pickup_window_start.date()

    ngos = (
        await db.execute(select(NgoProfile).where(NgoProfile.is_verified.is_(True)))
    ).scalars().all()

    scored: list[tuple[Decimal, Decimal | None, NgoProfile, dict, str]] = []
    for ngo in ngos:
        # 1. Service area check
        areas = (
            await db.execute(
                select(NgoServiceArea).where(
                    NgoServiceArea.ngo_profile_id == ngo.id,
                    NgoServiceArea.is_active.is_(True),
                )
            )
        ).scalars().all()
        if not areas:
            continue
        min_dist: float | None = None
        in_area = False
        for area in areas:
            dist = _haversine_km(
                float(pickup_loc.latitude),
                float(pickup_loc.longitude),
                float(area.center_latitude),
                float(area.center_longitude),
            )
            if dist <= float(area.max_radius_km):
                in_area = True
                if min_dist is None or dist < min_dist:
                    min_dist = dist
        if not in_area or min_dist is None:
            continue

        # 2. Accepted categories check
        accepted_cats = set(
            (
                await db.execute(
                    select(NgoAcceptedCategory.food_category_id).where(
                        NgoAcceptedCategory.ngo_profile_id == ngo.id
                    )
                )
            )
            .scalars()
            .all()
        )
        if not item_categories.issubset(accepted_cats):
            continue

        # 3. Capacity check (do not fabricate capacity)
        capacities = (
            await db.execute(
                select(NgoCapacity).where(
                    NgoCapacity.ngo_profile_id == ngo.id,
                    NgoCapacity.effective_date == pickup_date,
                    NgoCapacity.storage_type.in_(item_storages),
                )
            )
        ).scalars().all()
        total_avail_kg = sum((c.available_capacity_kg for c in capacities), Decimal("0.00"))
        if total_avail_kg < donation.total_estimated_weight_kg:
            continue

        # 4. Availability check (do not fabricate availability)
        avail_rows = (
            await db.execute(
                select(NgoAvailability).where(
                    NgoAvailability.ngo_profile_id == ngo.id,
                    NgoAvailability.day_of_week == pickup_dow,
                    NgoAvailability.is_active.is_(True),
                )
            )
        ).scalars().all()
        if not avail_rows:
            continue

        distance_score = max(0.0, 50.0 - min_dist)
        capacity_score = min(50.0, float(total_avail_kg / max(donation.total_estimated_weight_kg, Decimal("1.00"))) * 25.0)
        total_score = Decimal(str(round(min(100.0, distance_score + capacity_score), 2)))

        breakdown = {
            "verified_ngo": True,
            "within_service_area": True,
            "distance_km": round(min_dist, 2),
            "accepted_categories_match": True,
            "available_capacity_kg": str(total_avail_kg),
            "required_weight_kg": str(donation.total_estimated_weight_kg),
            "active_availability_windows": len(avail_rows),
        }
        rationale = (
            f"Verified NGO within {round(min_dist, 2)} km, accepts all categories, "
            f"has {total_avail_kg} kg capacity on {pickup_date} and {len(avail_rows)} active window(s)."
        )
        scored.append((total_score, Decimal(str(round(min_dist, 2))), ngo, breakdown, rationale))

    scored.sort(key=lambda item: item[0], reverse=True)
    for idx, (score, dist_km, ngo, breakdown, rationale) in enumerate(scored, start=1):
        db.add(
            MatchingCandidate(
                matching_request_id=req.id,
                ngo_profile_id=ngo.id,
                rank=idx,
                score=score,
                distance_km=dist_km,
                score_breakdown=breakdown,
                rationale=rationale,
            )
        )

    req.status = "completed"
    await db.commit()
    return await get_matching_request(db, current, req.id)


async def get_matching_request(
    db: AsyncSession, current: AuthenticatedUser, request_id: uuid.UUID
) -> MatchingRequest:
    req = (
        await db.execute(
            select(MatchingRequest)
            .options(selectinload(MatchingRequest.candidates))
            .where(MatchingRequest.id == request_id)
        )
    ).scalar_one_or_none()
    if req is None:
        raise NotFoundError("Matching request not found")
    await get_donation(db, current, req.donation_id)
    return req


async def list_matching_requests_for_donation(
    db: AsyncSession, current: AuthenticatedUser, donation_id: uuid.UUID
) -> list[MatchingRequest]:
    await get_donation(db, current, donation_id)
    stmt = (
        select(MatchingRequest)
        .options(selectinload(MatchingRequest.candidates))
        .where(MatchingRequest.donation_id == donation_id)
        .order_by(MatchingRequest.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def record_match_decision(
    db: AsyncSession,
    current: AuthenticatedUser,
    request_id: uuid.UUID,
    payload: MatchDecisionCreate,
) -> MatchDecision:
    req = await get_matching_request(db, current, request_id)
    candidate = (
        await db.execute(
            select(MatchingCandidate).where(
                MatchingCandidate.id == payload.candidate_id,
                MatchingCandidate.matching_request_id == req.id,
            )
        )
    ).scalar_one_or_none()
    if candidate is None:
        raise NotFoundError("Matching candidate not found for this request")

    decision = MatchDecision(
        matching_request_id=req.id,
        candidate_id=candidate.id,
        decided_by_user_id=current.user.id,
        outcome=payload.outcome,
        reason=payload.reason,
    )
    db.add(decision)
    await db.flush()

    db.add(
        AuditEvent(
            entity_type="match_decision",
            entity_id=decision.id,
            action=f"decision_{payload.outcome}",
            actor_type="user",
            actor_user_id=current.user.id,
            reason=payload.reason,
            after_state={
                "matching_request_id": str(req.id),
                "candidate_id": str(candidate.id),
                "ngo_profile_id": str(candidate.ngo_profile_id),
                "outcome": payload.outcome,
            },
        )
    )

    if payload.outcome == "accepted":
        donation = (
            await db.execute(select(Donation).where(Donation.id == req.donation_id))
        ).scalar_one()
        if donation.status == "matching":
            await set_db_actor(
                db,
                actor_type="user",
                actor_user_id=current.user.id,
                reason=payload.reason or "NGO match accepted",
            )
            donation.status = "matched"

    await db.commit()
    await db.refresh(decision)
    return decision


async def list_match_decisions(
    db: AsyncSession, current: AuthenticatedUser, request_id: uuid.UUID
) -> list[MatchDecision]:
    await get_matching_request(db, current, request_id)
    stmt = (
        select(MatchDecision)
        .where(MatchDecision.matching_request_id == request_id)
        .order_by(MatchDecision.created_at)
    )
    return list((await db.execute(stmt)).scalars().all())
