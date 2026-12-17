"""Service layer for food categories and donation lifecycle management."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies.auth import (
    AuthenticatedUser,
    get_user_organisation_ids,
    require_org_access,
)
from app.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.database.actor import set_db_actor
from app.database.models import (
    AuditEvent,
    Donation,
    DonationItem,
    DonationStatusHistory,
    FoodCategory,
    Location,
)
from app.schemas.donations import (
    DonationCreate,
    DonationItemSafetyUpdate,
    DonationUpdate,
    FoodCategoryCreate,
)
from app.services.notifications import (
    dispatch_notification_emails,
    notify_org_members,
    notify_role_holders,
)


async def create_food_category(
    db: AsyncSession, current: AuthenticatedUser, payload: FoodCategoryCreate
) -> FoodCategory:
    if not current.has_any_role("admin", "operator"):
        raise ForbiddenError("Requires admin or operator role to create food categories")
    cat = FoodCategory(
        code=payload.code.strip().lower(),
        name=payload.name.strip(),
        default_storage=payload.default_storage,
        default_shelf_life_hours=payload.default_shelf_life_hours,
        is_perishable=payload.is_perishable,
        is_active=True,
    )
    db.add(cat)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(f"Food category code '{cat.code}' already exists") from exc
    await db.refresh(cat)
    return cat


async def list_food_categories(db: AsyncSession) -> list[FoodCategory]:
    stmt = (
        select(FoodCategory)
        .where(FoodCategory.is_active.is_(True))
        .order_by(FoodCategory.name)
    )
    return list((await db.execute(stmt)).scalars().all())


async def create_donation(
    db: AsyncSession, current: AuthenticatedUser, payload: DonationCreate
) -> Donation:
    await require_org_access(db, current, payload.donor_organisation_id)

    loc = (await db.execute(select(Location).where(Location.id == payload.pickup_location_id))).scalar_one_or_none()
    if loc is None:
        raise NotFoundError("Pickup location not found")

    category_ids = {item.food_category_id for item in payload.items}
    found_cats = set(
        (
            await db.execute(
                select(FoodCategory.id).where(
                    FoodCategory.id.in_(category_ids),
                    FoodCategory.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    if found_cats != category_ids:
        raise BadRequestError("One or more food_category_id values are invalid or inactive")

    total_weight = sum((item.estimated_weight_kg for item in payload.items), Decimal("0.00"))

    await set_db_actor(
        db,
        actor_type="user",
        actor_user_id=current.user.id,
        reason="Donation created in draft",
    )
    donation = Donation(
        donor_organisation_id=payload.donor_organisation_id,
        created_by_user_id=current.user.id,
        pickup_location_id=payload.pickup_location_id,
        title=payload.title.strip(),
        description=payload.description,
        status="draft",
        total_estimated_weight_kg=total_weight,
        pickup_window_start=payload.pickup_window_start,
        pickup_window_end=payload.pickup_window_end,
        expires_at=payload.expires_at,
        is_demo=False,
    )
    db.add(donation)
    await db.flush()

    for item in payload.items:
        db.add(
            DonationItem(
                donation_id=donation.id,
                food_category_id=item.food_category_id,
                name=item.name.strip(),
                quantity=item.quantity,
                unit=item.unit.strip(),
                estimated_weight_kg=item.estimated_weight_kg,
                storage_requirement=item.storage_requirement,
                prepared_at=item.prepared_at,
                use_by_at=item.use_by_at,
                temperature_celsius=item.temperature_celsius,
                allergens=item.allergens,
                packaging_condition=item.packaging_condition,
            )
        )

    notif_ids = await notify_org_members(
        db,
        organisation_id=donation.donor_organisation_id,
        notification_type="donation_created",
        category="donations",
        title=f"New donation created: {donation.title}",
        message=f"Draft donation '{donation.title}' ({donation.total_estimated_weight_kg} kg) was created.",
        event_key=f"donation:{donation.id}:created",
        related_entity_type="donation",
        related_entity_id=donation.id,
        action_url="/donations",
        metadata={"donation_id": str(donation.id), "status": donation.status},
    )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)
    return await get_donation(db, current, donation.id)


async def list_donations(
    db: AsyncSession,
    current: AuthenticatedUser,
    *,
    status_filter: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Donation], int]:
    stmt = select(Donation).options(selectinload(Donation.items))
    count_stmt = select(func.count(Donation.id))

    if not current.has_any_role("admin", "operator", "human_reviewer", "logistics_coordinator", "verifier"):
        org_ids = await get_user_organisation_ids(db, current.user.id)
        if not org_ids:
            return [], 0
        stmt = stmt.where(Donation.donor_organisation_id.in_(org_ids))
        count_stmt = count_stmt.where(Donation.donor_organisation_id.in_(org_ids))

    if status_filter:
        stmt = stmt.where(Donation.status == status_filter)
        count_stmt = count_stmt.where(Donation.status == status_filter)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(stmt.order_by(Donation.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()
    return list(rows), int(total)


async def get_donation(
    db: AsyncSession, current: AuthenticatedUser, donation_id: uuid.UUID
) -> Donation:
    donation = (
        await db.execute(
            select(Donation).options(selectinload(Donation.items)).where(Donation.id == donation_id)
        )
    ).scalar_one_or_none()
    if donation is None:
        raise NotFoundError("Donation not found")

    if not current.has_any_role("admin", "operator", "human_reviewer", "logistics_coordinator", "verifier"):
        await require_org_access(db, current, donation.donor_organisation_id)
    return donation


async def update_donation(
    db: AsyncSession,
    current: AuthenticatedUser,
    donation_id: uuid.UUID,
    payload: DonationUpdate,
) -> Donation:
    donation = await get_donation(db, current, donation_id)
    await require_org_access(db, current, donation.donor_organisation_id)

    if donation.status not in ("draft", "submitted"):
        raise ConflictError(f"Donation in '{donation.status}' status cannot be edited")

    updates = payload.model_dump(exclude_unset=True)
    new_start = updates.get("pickup_window_start", donation.pickup_window_start)
    new_end = updates.get("pickup_window_end", donation.pickup_window_end)
    if new_end <= new_start:
        raise BadRequestError("pickup_window_end must be after pickup_window_start")

    for field, value in updates.items():
        setattr(donation, field, value)

    notif_ids = await notify_org_members(
        db,
        organisation_id=donation.donor_organisation_id,
        notification_type="donation_created",
        category="donations",
        title=f"New donation created: {donation.title}",
        message=f"Draft donation '{donation.title}' ({donation.total_estimated_weight_kg} kg) was created.",
        event_key=f"donation:{donation.id}:created",
        related_entity_type="donation",
        related_entity_id=donation.id,
        action_url="/donations",
        metadata={"donation_id": str(donation.id), "status": donation.status},
    )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)
    return await get_donation(db, current, donation.id)


EDITABLE_ITEM_SAFETY_STATUSES: tuple[str, ...] = (
    "draft",
    "submitted",
    "safety_pending",
    "safety_rejected",
)


def _serialize_item_safety_state(item: DonationItem, fields: set[str]) -> dict[str, object]:
    state: dict[str, object] = {}
    for field in sorted(fields):
        val = getattr(item, field)
        if hasattr(val, "isoformat"):
            state[field] = val.isoformat()
        else:
            state[field] = val
    return state


async def update_donation_item_safety_metadata(
    db: AsyncSession,
    current: AuthenticatedUser,
    donation_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: DonationItemSafetyUpdate,
) -> Donation:
    """Update safety metadata on a donation item and record an audit event."""
    donation = await get_donation(db, current, donation_id)
    if not current.has_any_role("admin", "operator"):
        await require_org_access(db, current, donation.donor_organisation_id)

    if donation.status not in EDITABLE_ITEM_SAFETY_STATUSES:
        raise ConflictError(
            f"Donation in '{donation.status}' status cannot have item safety metadata edited"
        )

    item = next((row for row in donation.items if row.id == item_id), None)
    if item is None:
        raise NotFoundError("Donation item not found")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise BadRequestError("No safety metadata fields provided to update")

    eff_prepared = updates.get("prepared_at", item.prepared_at)
    eff_use_by = updates.get("use_by_at", item.use_by_at)
    if eff_prepared is not None and eff_use_by is not None and eff_use_by < eff_prepared:
        raise BadRequestError("use_by_at must be on or after prepared_at")

    fields = set(updates.keys())
    before_state = _serialize_item_safety_state(item, fields)

    for field, value in updates.items():
        setattr(item, field, value)

    after_state = _serialize_item_safety_state(item, fields)

    await set_db_actor(
        db,
        actor_type="user",
        actor_user_id=current.user.id,
        reason="Updated donation item safety metadata",
    )
    db.add(
        AuditEvent(
            entity_type="donation_item",
            entity_id=item.id,
            action="update_safety_metadata",
            actor_type="user",
            actor_user_id=current.user.id,
            reason="Updated donation item safety metadata",
            before_state=before_state,
            after_state=after_state,
        )
    )
    notif_ids = await notify_org_members(
        db,
        organisation_id=donation.donor_organisation_id,
        notification_type="donation_created",
        category="donations",
        title=f"New donation created: {donation.title}",
        message=f"Draft donation '{donation.title}' ({donation.total_estimated_weight_kg} kg) was created.",
        event_key=f"donation:{donation.id}:created",
        related_entity_type="donation",
        related_entity_id=donation.id,
        action_url="/donations",
        metadata={"donation_id": str(donation.id), "status": donation.status},
    )
    await db.commit()
    await dispatch_notification_emails(db, notif_ids)
    return await get_donation(db, current, donation.id)


async def transition_donation_status(
    db: AsyncSession,
    current: AuthenticatedUser,
    donation_id: uuid.UUID,
    *,
    target_status: str,
    reason: str | None = None,
    require_donor_org: bool = True,
) -> Donation:
    donation = await get_donation(db, current, donation_id)
    if require_donor_org and not current.has_any_role("admin", "operator"):
        await require_org_access(db, current, donation.donor_organisation_id)

    await set_db_actor(
        db,
        actor_type="user",
        actor_user_id=current.user.id,
        reason=reason or f"Transition donation to {target_status}",
    )
    donation.status = target_status
    notif_ids = await notify_org_members(
        db,
        organisation_id=donation.donor_organisation_id,
        notification_type="donation_status_changed",
        category="donations",
        title=f"Donation status updated: {donation.title}",
        message=f"Donation '{donation.title}' transitioned to '{target_status}'.",
        event_key=f"donation:{donation.id}:status:{target_status}",
        related_entity_type="donation",
        related_entity_id=donation.id,
        action_url="/donations",
        metadata={"donation_id": str(donation.id), "status": target_status},
    )
    if target_status in ("submitted", "safety_pending"):
        notif_ids.extend(
            await notify_role_holders(
                db,
                role_names=("human_reviewer",),
                exclude_user_id=donation.created_by_user_id,
                organisation_id=donation.donor_organisation_id,
                notification_type="safety_review_required",
                category="food_safety",
                title=f"Food safety review needed: {donation.title}",
                message=f"Donation '{donation.title}' is awaiting human food-safety assessment and review.",
                event_key=f"donation:{donation.id}:safety_attention:{target_status}",
                related_entity_type="donation",
                related_entity_id=donation.id,
                action_url="/donations",
                metadata={"donation_id": str(donation.id), "status": target_status},
            )
        )
    try:
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        raise ConflictError(f"Cannot transition donation to '{target_status}': {exc.orig}") from exc

    await dispatch_notification_emails(db, notif_ids)
    return await get_donation(db, current, donation.id)


async def get_donation_history(
    db: AsyncSession, current: AuthenticatedUser, donation_id: uuid.UUID
) -> list[DonationStatusHistory]:
    await get_donation(db, current, donation_id)
    stmt = (
        select(DonationStatusHistory)
        .where(DonationStatusHistory.donation_id == donation_id)
        .order_by(DonationStatusHistory.created_at)
    )
    return list((await db.execute(stmt)).scalars().all())
