"""Platform-wide administration business logic, RBAC safeguards, audit logging, and notifications."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.dependencies.auth import AuthenticatedUser
from app.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.security import revoke_user_sessions
from app.database.models import (
    AuditEvent,
    DonorProfile,
    NgoProfile,
    NgoVerification,
    Organisation,
    OrganisationMembership,
    Role,
    User,
    UserPlatformRole,
)
from app.schemas.admin import (
    AdminOrganisationDetail,
    AdminOrganisationMemberItem,
    AdminOrganisationSummary,
    AdminOverviewResponse,
    AdminPermissionInfo,
    AdminRoleAssignmentItem,
    AdminRoleInfo,
    AdminUserDetail,
    AdminUserMembershipItem,
    AdminUserSummary,
    AssignRoleRequest,
    UpdateMembershipRoleRequest,
)
from app.schemas.audit import AuditEventResponse
from app.schemas.common import PaginatedResponse
from app.services.notifications import create_notifications_for_users


async def _count_active_platform_admins(db: AsyncSession) -> int:
    stmt = (
        select(func.count(UserPlatformRole.id))
        .join(Role, Role.id == UserPlatformRole.role_id)
        .join(User, User.id == UserPlatformRole.user_id)
        .where(
            Role.name == "platform_admin",
            UserPlatformRole.is_active.is_(True),
            User.is_active.is_(True),
        )
    )
    return int((await db.execute(stmt)).scalar_one() or 0)


async def _user_active_roles_map(db: AsyncSession, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    if not user_ids:
        return {}
    stmt = (
        select(UserPlatformRole.user_id, Role.name)
        .join(Role, Role.id == UserPlatformRole.role_id)
        .where(
            UserPlatformRole.user_id.in_(user_ids),
            UserPlatformRole.is_active.is_(True),
        )
        .order_by(Role.name.asc())
    )
    out: dict[uuid.UUID, list[str]] = {uid: [] for uid in user_ids}
    for uid, rname in (await db.execute(stmt)).all():
        out.setdefault(uid, []).append(rname)
    return out


async def get_admin_overview(db: AsyncSession) -> AdminOverviewResponse:
    total_users = int((await db.execute(select(func.count(User.id)))).scalar_one() or 0)
    active_users = int(
        (await db.execute(select(func.count(User.id)).where(User.is_active.is_(True)))).scalar_one() or 0
    )
    email_verified = int(
        (await db.execute(select(func.count(User.id)).where(User.email_verified.is_(True)))).scalar_one() or 0
    )
    total_orgs = int((await db.execute(select(func.count(Organisation.id)))).scalar_one() or 0)
    active_orgs = int(
        (
            await db.execute(select(func.count(Organisation.id)).where(Organisation.is_active.is_(True)))
        ).scalar_one()
        or 0
    )

    ngo_rows = (
        await db.execute(
            select(NgoVerification.status, func.count(NgoVerification.id)).group_by(
                NgoVerification.status
            )
        )
    ).all()
    ngo_summary = {str(status): int(count) for status, count in ngo_rows}

    recent_audit = (
        await db.execute(
            select(AuditEvent)
            .where(
                AuditEvent.action.in_(
                    [
                        "platform_admin_bootstrapped",
                        "user_suspended",
                        "user_reactivated",
                        "organisation_suspended",
                        "organisation_reactivated",
                        "platform_role_assigned",
                        "platform_role_revoked",
                        "organisation_membership_updated",
                    ]
                )
            )
            .order_by(AuditEvent.created_at.desc())
            .limit(10)
        )
    ).scalars().all()

    return AdminOverviewResponse(
        total_users=total_users,
        active_users=active_users,
        suspended_users=max(0, total_users - active_users),
        email_verified_users=email_verified,
        unverified_users=max(0, total_users - email_verified),
        total_organisations=total_orgs,
        active_organisations=active_orgs,
        suspended_organisations=max(0, total_orgs - active_orgs),
        ngo_verification_summary=ngo_summary,
        recent_admin_activity=[AuditEventResponse.model_validate(r) for r in recent_audit],
    )


async def list_admin_users(
    db: AsyncSession,
    *,
    q: str | None = None,
    is_active: bool | None = None,
    email_verified: bool | None = None,
    role: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResponse[AdminUserSummary]:
    stmt = select(User)
    count_stmt = select(func.count(User.id))

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        cond = or_(User.email.ilike(pattern), User.full_name.ilike(pattern))
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
        count_stmt = count_stmt.where(User.is_active.is_(is_active))
    if email_verified is not None:
        stmt = stmt.where(User.email_verified.is_(email_verified))
        count_stmt = count_stmt.where(User.email_verified.is_(email_verified))
    if role and role.strip():
        role_subq = (
            select(UserPlatformRole.user_id)
            .join(Role, Role.id == UserPlatformRole.role_id)
            .where(Role.name == role.strip(), UserPlatformRole.is_active.is_(True))
        )
        stmt = stmt.where(User.id.in_(role_subq))
        count_stmt = count_stmt.where(User.id.in_(role_subq))

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    users = list(
        (
            await db.execute(
                stmt.order_by(User.created_at.desc(), User.id.asc()).limit(limit).offset(offset)
            )
        )
        .scalars()
        .all()
    )
    roles_map = await _user_active_roles_map(db, [u.id for u in users])
    items = [
        AdminUserSummary(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            is_active=u.is_active,
            is_verified=u.is_verified,
            email_verified=u.email_verified,
            is_demo=u.is_demo,
            roles=roles_map.get(u.id, []),
            last_login_at=u.last_login_at,
            suspended_at=u.suspended_at,
            suspended_reason=u.suspended_reason,
            created_at=u.created_at,
        )
        for u in users
    ]
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


async def get_admin_user_detail(db: AsyncSession, user_id: uuid.UUID) -> AdminUserDetail:
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found", code="user_not_found")

    membership_rows = (
        await db.execute(
            select(OrganisationMembership, Organisation)
            .join(Organisation, Organisation.id == OrganisationMembership.organisation_id)
            .where(OrganisationMembership.user_id == user.id)
            .order_by(OrganisationMembership.created_at.desc())
        )
    ).all()
    memberships = [
        AdminUserMembershipItem(
            id=m.id,
            organisation_id=org.id,
            organisation_name=org.name,
            org_type=org.org_type,
            role=m.role,
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m, org in membership_rows
    ]

    role_rows = (
        await db.execute(
            select(UserPlatformRole, Role)
            .join(Role, Role.id == UserPlatformRole.role_id)
            .where(UserPlatformRole.user_id == user.id)
            .order_by(UserPlatformRole.created_at.desc())
        )
    ).all()
    assignments = [
        AdminRoleAssignmentItem(
            id=upr.id,
            role_id=r.id,
            role_name=r.name,
            is_active=upr.is_active,
            granted_by_user_id=upr.granted_by_user_id,
            created_at=upr.created_at,
            expires_at=upr.expires_at,
        )
        for upr, r in role_rows
    ]
    active_roles = sorted({a.role_name for a in assignments if a.is_active})

    return AdminUserDetail(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        email_verified=user.email_verified,
        email_verified_at=user.email_verified_at,
        is_demo=user.is_demo,
        roles=active_roles,
        last_login_at=user.last_login_at,
        suspended_at=user.suspended_at,
        suspended_reason=user.suspended_reason,
        suspended_by_user_id=user.suspended_by_user_id,
        created_at=user.created_at,
        updated_at=user.updated_at,
        memberships=memberships,
        role_assignments=assignments,
    )


async def suspend_user_account(
    db: AsyncSession,
    actor: AuthenticatedUser,
    user_id: uuid.UUID,
    reason: str,
) -> AdminUserDetail:
    if actor.user.id == user_id:
        raise BadRequestError(
            "Administrators cannot suspend their own account.",
            code="self_suspension_forbidden",
        )

    user = (
        await db.execute(select(User).where(User.id == user_id).with_for_update())
    ).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found", code="user_not_found")
    if not user.is_active:
        raise ConflictError("User account is already suspended.", code="already_suspended")

    target_roles = (await _user_active_roles_map(db, [user.id])).get(user.id, [])
    if "platform_admin" in target_roles and await _count_active_platform_admins(db) <= 1:
        raise ConflictError(
            "Cannot suspend the last active platform_admin account.",
            code="last_platform_admin_protected",
        )

    now = datetime.now(timezone.utc)
    user.is_active = False
    user.suspended_at = now
    user.suspended_reason = reason
    user.suspended_by_user_id = actor.user.id

    db.add(
        AuditEvent(
            entity_type="user",
            entity_id=user.id,
            action="user_suspended",
            actor_type="user",
            actor_user_id=actor.user.id,
            reason=reason,
            before_state={"is_active": True},
            after_state={"is_active": False, "suspended_at": now.isoformat(), "reason": reason},
        )
    )
    await create_notifications_for_users(
        db,
        recipient_user_ids=[user.id],
        notification_type="account_status_changed",
        category="account",
        title="Account suspended",
        message=f"Your account has been suspended by a platform administrator. Reason: {reason}",
        related_entity_type="user",
        related_entity_id=user.id,
        action_url="/settings",
        event_key=f"user_suspended:{user.id}:{int(now.timestamp())}",
        is_security_critical=True,
    )
    await db.commit()
    await revoke_user_sessions(user.id, int(now.timestamp()))
    return await get_admin_user_detail(db, user.id)


async def reactivate_user_account(
    db: AsyncSession,
    actor: AuthenticatedUser,
    user_id: uuid.UUID,
    reason: str,
) -> AdminUserDetail:
    user = (
        await db.execute(select(User).where(User.id == user_id).with_for_update())
    ).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found", code="user_not_found")
    if user.is_active:
        raise ConflictError("User account is already active.", code="already_active")

    now = datetime.now(timezone.utc)
    prev_reason = user.suspended_reason
    user.is_active = True
    user.suspended_at = None
    user.suspended_reason = None
    user.suspended_by_user_id = None
    # Note: email_verified is intentionally preserved as-is; revoked roles are NOT auto-restored.

    db.add(
        AuditEvent(
            entity_type="user",
            entity_id=user.id,
            action="user_reactivated",
            actor_type="user",
            actor_user_id=actor.user.id,
            reason=reason,
            before_state={"is_active": False, "suspended_reason": prev_reason},
            after_state={"is_active": True, "email_verified": user.email_verified},
        )
    )
    await create_notifications_for_users(
        db,
        recipient_user_ids=[user.id],
        notification_type="account_status_changed",
        category="account",
        title="Account reactivated",
        message="Your FoodLoop AI account has been reactivated by a platform administrator.",
        related_entity_type="user",
        related_entity_id=user.id,
        action_url="/settings",
        event_key=f"user_reactivated:{user.id}:{int(now.timestamp())}",
        is_security_critical=True,
    )
    await db.commit()
    return await get_admin_user_detail(db, user.id)


async def list_admin_organisations(
    db: AsyncSession,
    *,
    q: str | None = None,
    org_type: str | None = None,
    is_active: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResponse[AdminOrganisationSummary]:
    stmt = select(Organisation)
    count_stmt = select(func.count(Organisation.id))

    if q and q.strip():
        cond = Organisation.name.ilike(f"%{q.strip()}%")
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if org_type and org_type.strip():
        stmt = stmt.where(Organisation.org_type == org_type.strip())
        count_stmt = count_stmt.where(Organisation.org_type == org_type.strip())
    if is_active is not None:
        stmt = stmt.where(Organisation.is_active.is_(is_active))
        count_stmt = count_stmt.where(Organisation.is_active.is_(is_active))

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    orgs = list(
        (
            await db.execute(
                stmt.order_by(Organisation.created_at.desc(), Organisation.id.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    org_ids = [o.id for o in orgs]
    ngo_map: dict[uuid.UUID, str] = {}
    donor_set: set[uuid.UUID] = set()
    member_counts: dict[uuid.UUID, int] = {}

    if org_ids:
        for oid, is_ver in (
            await db.execute(
                select(NgoProfile.organisation_id, NgoProfile.is_verified).where(
                    NgoProfile.organisation_id.in_(org_ids)
                )
            )
        ).all():
            ngo_map[oid] = "verified" if is_ver else "pending"
        for oid, vstat in (
            await db.execute(
                select(NgoProfile.organisation_id, NgoVerification.status)
                .join(NgoVerification, NgoVerification.ngo_profile_id == NgoProfile.id)
                .where(NgoProfile.organisation_id.in_(org_ids))
                .order_by(NgoVerification.created_at.asc())
            )
        ).all():
            ngo_map[oid] = str(vstat)
        for (oid,) in (
            await db.execute(
                select(DonorProfile.organisation_id).where(DonorProfile.organisation_id.in_(org_ids))
            )
        ).all():
            donor_set.add(oid)
        for oid, cnt in (
            await db.execute(
                select(
                    OrganisationMembership.organisation_id,
                    func.count(OrganisationMembership.id),
                )
                .where(OrganisationMembership.organisation_id.in_(org_ids))
                .group_by(OrganisationMembership.organisation_id)
            )
        ).all():
            member_counts[oid] = int(cnt)

    items = [
        AdminOrganisationSummary(
            id=o.id,
            name=o.name,
            org_type=o.org_type,
            registration_number=o.registration_number,
            contact_email=o.contact_email,
            is_active=o.is_active,
            is_demo=o.is_demo,
            ngo_verification_status=ngo_map.get(o.id),
            has_donor_profile=o.id in donor_set,
            member_count=member_counts.get(o.id, 0),
            suspended_at=o.suspended_at,
            suspended_reason=o.suspended_reason,
            created_at=o.created_at,
        )
        for o in orgs
    ]
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


async def get_admin_organisation_detail(
    db: AsyncSession, organisation_id: uuid.UUID
) -> AdminOrganisationDetail:
    org = (
        await db.execute(select(Organisation).where(Organisation.id == organisation_id))
    ).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organisation not found", code="organisation_not_found")

    ngo_profile = (
        await db.execute(select(NgoProfile).where(NgoProfile.organisation_id == org.id))
    ).scalar_one_or_none()
    ngo_status: str | None = None
    if ngo_profile is not None:
        latest_ver = (
            await db.execute(
                select(NgoVerification.status)
                .where(NgoVerification.ngo_profile_id == ngo_profile.id)
                .order_by(NgoVerification.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        ngo_status = str(latest_ver) if latest_ver else ("verified" if ngo_profile.is_verified else "pending")
    has_donor = (
        await db.execute(select(DonorProfile.id).where(DonorProfile.organisation_id == org.id))
    ).scalar_one_or_none() is not None

    mem_rows = (
        await db.execute(
            select(OrganisationMembership, User)
            .join(User, User.id == OrganisationMembership.user_id)
            .where(OrganisationMembership.organisation_id == org.id)
            .order_by(OrganisationMembership.created_at.desc())
        )
    ).all()
    memberships = [
        AdminOrganisationMemberItem(
            id=m.id,
            user_id=u.id,
            user_email=u.email,
            user_full_name=u.full_name,
            role=m.role,
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m, u in mem_rows
    ]

    audit_rows = (
        await db.execute(
            select(AuditEvent)
            .where(
                AuditEvent.entity_type == "organisation",
                AuditEvent.entity_id == org.id,
            )
            .order_by(AuditEvent.created_at.desc())
            .limit(20)
        )
    ).scalars().all()

    return AdminOrganisationDetail(
        id=org.id,
        name=org.name,
        org_type=org.org_type,
        registration_number=org.registration_number,
        contact_email=org.contact_email,
        contact_phone=org.contact_phone,
        website=org.website,
        is_active=org.is_active,
        is_demo=org.is_demo,
        ngo_verification_status=str(ngo_status) if ngo_status else None,
        has_donor_profile=has_donor,
        member_count=len(memberships),
        suspended_at=org.suspended_at,
        suspended_reason=org.suspended_reason,
        suspended_by_user_id=org.suspended_by_user_id,
        created_at=org.created_at,
        updated_at=org.updated_at,
        memberships=memberships,
        recent_audit_events=[AuditEventResponse.model_validate(a) for a in audit_rows],
    )


async def suspend_organisation(
    db: AsyncSession,
    actor: AuthenticatedUser,
    organisation_id: uuid.UUID,
    reason: str,
) -> AdminOrganisationDetail:
    org = (
        await db.execute(select(Organisation).where(Organisation.id == organisation_id).with_for_update())
    ).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organisation not found", code="organisation_not_found")
    if not org.is_active:
        raise ConflictError("Organisation is already suspended.", code="already_suspended")

    now = datetime.now(timezone.utc)
    org.is_active = False
    org.suspended_at = now
    org.suspended_reason = reason
    org.suspended_by_user_id = actor.user.id

    db.add(
        AuditEvent(
            entity_type="organisation",
            entity_id=org.id,
            action="organisation_suspended",
            actor_type="user",
            actor_user_id=actor.user.id,
            reason=reason,
            before_state={"is_active": True},
            after_state={"is_active": False, "suspended_at": now.isoformat(), "reason": reason},
        )
    )
    member_user_ids = list(
        (
            await db.execute(
                select(OrganisationMembership.user_id).where(
                    OrganisationMembership.organisation_id == org.id,
                    OrganisationMembership.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    if member_user_ids:
        await create_notifications_for_users(
            db,
            recipient_user_ids=member_user_ids,
            organisation_id=org.id,
            notification_type="account_status_changed",
            category="account",
            title=f"Organisation suspended: {org.name}",
            message=f"Organisation '{org.name}' has been suspended by a platform administrator. Reason: {reason}",
            related_entity_type="organisation",
            related_entity_id=org.id,
            action_url="/settings",
            event_key=f"org_suspended:{org.id}:{int(now.timestamp())}",
            is_security_critical=True,
        )
    await db.commit()
    return await get_admin_organisation_detail(db, org.id)


async def reactivate_organisation(
    db: AsyncSession,
    actor: AuthenticatedUser,
    organisation_id: uuid.UUID,
    reason: str,
) -> AdminOrganisationDetail:
    org = (
        await db.execute(select(Organisation).where(Organisation.id == organisation_id).with_for_update())
    ).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Organisation not found", code="organisation_not_found")
    if org.is_active:
        raise ConflictError("Organisation is already active.", code="already_active")

    now = datetime.now(timezone.utc)
    prev_reason = org.suspended_reason
    org.is_active = True
    org.suspended_at = None
    org.suspended_reason = None
    org.suspended_by_user_id = None

    db.add(
        AuditEvent(
            entity_type="organisation",
            entity_id=org.id,
            action="organisation_reactivated",
            actor_type="user",
            actor_user_id=actor.user.id,
            reason=reason,
            before_state={"is_active": False, "suspended_reason": prev_reason},
            after_state={"is_active": True},
        )
    )
    member_user_ids = list(
        (
            await db.execute(
                select(OrganisationMembership.user_id).where(
                    OrganisationMembership.organisation_id == org.id,
                    OrganisationMembership.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    if member_user_ids:
        await create_notifications_for_users(
            db,
            recipient_user_ids=member_user_ids,
            organisation_id=org.id,
            notification_type="account_status_changed",
            category="account",
            title=f"Organisation reactivated: {org.name}",
            message=f"Organisation '{org.name}' has been reactivated by a platform administrator.",
            related_entity_type="organisation",
            related_entity_id=org.id,
            action_url="/settings",
            event_key=f"org_reactivated:{org.id}:{int(now.timestamp())}",
            is_security_critical=True,
        )
    await db.commit()
    return await get_admin_organisation_detail(db, org.id)


async def update_organisation_membership_role(
    db: AsyncSession,
    actor: AuthenticatedUser,
    organisation_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: UpdateMembershipRoleRequest,
) -> AdminOrganisationMemberItem:
    membership = (
        await db.execute(
            select(OrganisationMembership)
            .where(
                OrganisationMembership.id == membership_id,
                OrganisationMembership.organisation_id == organisation_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if membership is None:
        raise NotFoundError("Organisation membership not found", code="membership_not_found")

    user = (await db.execute(select(User).where(User.id == membership.user_id))).scalar_one()
    prev_state = {"role": membership.role, "is_active": membership.is_active}
    membership.role = payload.role
    membership.is_active = payload.is_active

    db.add(
        AuditEvent(
            entity_type="organisation",
            entity_id=organisation_id,
            action="organisation_membership_updated",
            actor_type="user",
            actor_user_id=actor.user.id,
            reason=payload.reason,
            before_state=prev_state,
            after_state={
                "membership_id": str(membership.id),
                "user_id": str(user.id),
                "role": membership.role,
                "is_active": membership.is_active,
            },
        )
    )
    await db.commit()
    return AdminOrganisationMemberItem(
        id=membership.id,
        user_id=user.id,
        user_email=user.email,
        user_full_name=user.full_name,
        role=membership.role,
        is_active=membership.is_active,
        created_at=membership.created_at,
    )


async def list_admin_roles(db: AsyncSession) -> list[AdminRoleInfo]:
    roles = list(
        (
            await db.execute(
                select(Role).options(selectinload(Role.permissions)).order_by(Role.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        AdminRoleInfo(
            id=r.id,
            name=r.name,
            description=r.description,
            is_system=r.is_system,
            permissions=[
                AdminPermissionInfo(permission_key=p.permission_key, description=p.description)
                for p in sorted(r.permissions, key=lambda x: x.permission_key)
            ],
        )
        for r in roles
    ]


async def list_user_role_assignments(
    db: AsyncSession, user_id: uuid.UUID
) -> list[AdminRoleAssignmentItem]:
    user = (await db.execute(select(User.id).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found", code="user_not_found")
    rows = (
        await db.execute(
            select(UserPlatformRole, Role)
            .join(Role, Role.id == UserPlatformRole.role_id)
            .where(UserPlatformRole.user_id == user_id)
            .order_by(UserPlatformRole.created_at.desc())
        )
    ).all()
    return [
        AdminRoleAssignmentItem(
            id=upr.id,
            role_id=r.id,
            role_name=r.name,
            is_active=upr.is_active,
            granted_by_user_id=upr.granted_by_user_id,
            created_at=upr.created_at,
            expires_at=upr.expires_at,
        )
        for upr, r in rows
    ]


async def assign_platform_role(
    db: AsyncSession,
    actor: AuthenticatedUser,
    user_id: uuid.UUID,
    payload: AssignRoleRequest,
) -> AdminRoleAssignmentItem:
    if not payload.confirm:
        raise BadRequestError("Explicit confirmation is required for role assignment.")
    if actor.user.id == user_id:
        raise ForbiddenError(
            "Users cannot assign platform roles to themselves.",
            code="self_role_modification_forbidden",
        )

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found", code="user_not_found")

    role = (await db.execute(select(Role).where(Role.name == payload.role_name))).scalar_one_or_none()
    if role is None:
        raise NotFoundError(f"Role '{payload.role_name}' not found", code="role_not_found")

    existing = (
        await db.execute(
            select(UserPlatformRole)
            .where(UserPlatformRole.user_id == user.id, UserPlatformRole.role_id == role.id)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if existing is not None and existing.is_active:
        raise ConflictError(
            f"User already holds active role '{role.name}'.",
            code="duplicate_role_assignment",
        )

    if existing is None:
        assignment = UserPlatformRole(
            user_id=user.id,
            role_id=role.id,
            granted_by_user_id=actor.user.id,
            is_active=True,
        )
        db.add(assignment)
        await db.flush()
    else:
        existing.is_active = True
        existing.granted_by_user_id = actor.user.id
        assignment = existing

    now = datetime.now(timezone.utc)
    db.add(
        AuditEvent(
            entity_type="user",
            entity_id=user.id,
            action="platform_role_assigned",
            actor_type="user",
            actor_user_id=actor.user.id,
            reason=payload.reason,
            before_state={"role": role.name, "was_active": False},
            after_state={
                "target_user_id": str(user.id),
                "role_id": str(role.id),
                "role": role.name,
                "is_active": True,
            },
        )
    )
    await create_notifications_for_users(
        db,
        recipient_user_ids=[user.id],
        notification_type="account_status_changed",
        category="account",
        title=f"Platform role assigned: {role.name}",
        message=f"You have been assigned the '{role.name}' platform role. Reason: {payload.reason}",
        related_entity_type="user",
        related_entity_id=user.id,
        action_url="/settings",
        event_key=f"role_assigned:{user.id}:{role.id}:{int(now.timestamp())}",
        is_security_critical=True,
    )
    await db.commit()
    await db.refresh(assignment)
    return AdminRoleAssignmentItem(
        id=assignment.id,
        role_id=role.id,
        role_name=role.name,
        is_active=assignment.is_active,
        granted_by_user_id=assignment.granted_by_user_id,
        created_at=assignment.created_at,
        expires_at=assignment.expires_at,
    )


async def revoke_platform_role(
    db: AsyncSession,
    actor: AuthenticatedUser,
    user_id: uuid.UUID,
    role_id: uuid.UUID,
    reason: str,
) -> AdminRoleAssignmentItem:
    if actor.user.id == user_id:
        raise ForbiddenError(
            "Users cannot modify or revoke their own platform roles.",
            code="self_role_modification_forbidden",
        )

    assignment = (
        await db.execute(
            select(UserPlatformRole)
            .where(UserPlatformRole.user_id == user_id, UserPlatformRole.role_id == role_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if assignment is None or not assignment.is_active:
        raise NotFoundError("Active role assignment not found", code="role_assignment_not_found")

    role = (await db.execute(select(Role).where(Role.id == role_id))).scalar_one()
    if role.name == "platform_admin" and await _count_active_platform_admins(db) <= 1:
        raise ConflictError(
            "Cannot revoke the last active platform_admin role.",
            code="last_platform_admin_protected",
        )

    assignment.is_active = False
    now = datetime.now(timezone.utc)
    db.add(
        AuditEvent(
            entity_type="user",
            entity_id=user_id,
            action="platform_role_revoked",
            actor_type="user",
            actor_user_id=actor.user.id,
            reason=reason,
            before_state={"role_id": str(role.id), "role": role.name, "is_active": True},
            after_state={"role_id": str(role.id), "role": role.name, "is_active": False},
        )
    )
    await create_notifications_for_users(
        db,
        recipient_user_ids=[user_id],
        notification_type="account_status_changed",
        category="account",
        title=f"Platform role revoked: {role.name}",
        message=f"Your '{role.name}' platform role was revoked. Reason: {reason}",
        related_entity_type="user",
        related_entity_id=user_id,
        action_url="/settings",
        event_key=f"role_revoked:{user_id}:{role.id}:{int(now.timestamp())}",
        is_security_critical=True,
    )
    await db.commit()
    return AdminRoleAssignmentItem(
        id=assignment.id,
        role_id=role.id,
        role_name=role.name,
        is_active=assignment.is_active,
        granted_by_user_id=assignment.granted_by_user_id,
        created_at=assignment.created_at,
        expires_at=assignment.expires_at,
    )


async def list_admin_audit_events(
    db: AsyncSession,
    *,
    entity_type: str | None = None,
    action: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    entity_id: uuid.UUID | None = None,
    limit: int = 25,
    offset: int = 0,
) -> PaginatedResponse[AuditEventResponse]:
    stmt = select(AuditEvent)
    count_stmt = select(func.count(AuditEvent.id))

    if entity_type and entity_type.strip():
        stmt = stmt.where(AuditEvent.entity_type == entity_type.strip())
        count_stmt = count_stmt.where(AuditEvent.entity_type == entity_type.strip())
    if action and action.strip():
        stmt = stmt.where(AuditEvent.action == action.strip())
        count_stmt = count_stmt.where(AuditEvent.action == action.strip())
    if actor_user_id is not None:
        stmt = stmt.where(AuditEvent.actor_user_id == actor_user_id)
        count_stmt = count_stmt.where(AuditEvent.actor_user_id == actor_user_id)
    if entity_id is not None:
        stmt = stmt.where(AuditEvent.entity_id == entity_id)
        count_stmt = count_stmt.where(AuditEvent.entity_id == entity_id)

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (
        await db.execute(stmt.order_by(AuditEvent.created_at.desc()).limit(limit).offset(offset))
    ).scalars().all()
    return PaginatedResponse(
        items=[AuditEventResponse.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
