"""Integration and security tests for Phase 20 platform-wide administration on foodloop_test."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.security import create_access_token
from app.database.models import (
    AuditEvent,
    Notification,
    Organisation,
    OrganisationMembership,
    Role,
    User,
    UserPlatformRole,
)
from app.database.session import get_db
from app.main import create_app
from app.services.admin_bootstrap import bootstrap_platform_admin
from app.core.errors import ConflictError

pytestmark = pytest.mark.integration


@pytest.fixture
async def p20_client() -> AsyncIterator[tuple[AsyncClient, AsyncSession]]:
    test_url = get_settings().database_url.set(database="foodloop_test")
    assert test_url.database == "foodloop_test"
    engine = create_async_engine(test_url, poolclass=NullPool)

    async with engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)

        async def _override_get_db() -> AsyncIterator[AsyncSession]:
            yield session

        app = create_app()
        app.dependency_overrides[get_db] = _override_get_db
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, session

        await session.close()
        await outer_tx.rollback()
    await engine.dispose()


async def _make_user(
    client: AsyncClient,
    session: AsyncSession,
    prefix: str,
    roles: tuple[str, ...] = (),
    *,
    email_verified: bool = True,
) -> tuple[str, uuid.UUID, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.test"
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": f"Test {prefix}", "password": "StrongPassword123!"},
    )
    assert res.status_code == 201
    uid = uuid.UUID(res.json()["id"])
    user_row = (await session.execute(select(User).where(User.id == uid))).scalar_one()
    user_row.email_verified = email_verified
    user_row.is_verified = email_verified
    for rname in roles:
        role = (await session.execute(select(Role).where(Role.name == rname))).scalar_one()
        existing = (
            await session.execute(
                select(UserPlatformRole).where(
                    UserPlatformRole.user_id == uid,
                    UserPlatformRole.role_id == role.id,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            session.add(UserPlatformRole(user_id=uid, role_id=role.id, is_active=True))
    await session.commit()
    token, _, _ = create_access_token(str(uid), roles=list(roles))
    return token, uid, email


async def test_phase20_bootstrap_rbac_suspension_roles_orgs_and_audit(
    p20_client: tuple[AsyncClient, AsyncSession],
) -> None:
    client, session = p20_client

    # 1. Ordinary registered user does NOT automatically get platform_admin
    donor_tok, donor_id, donor_email = await _make_user(client, session, "p20_donor", roles=("donor",))
    assert (
        await client.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {donor_tok}"})
    ).status_code == 403

    # 2. Safe one-time bootstrap provisions platform_admin and blocks repeated bootstrap
    # Temporarily deactivate any pre-existing platform_admin inside this rolled-back test tx
    # so the test remains independent of whether foodloop_test already has a bootstrapped admin.
    p_admin_role_id_row = (
        await session.execute(select(Role.id).where(Role.name == "platform_admin"))
    ).scalar_one_or_none()
    if p_admin_role_id_row is not None:
        await session.execute(
            update(UserPlatformRole)
            .where(
                UserPlatformRole.role_id == p_admin_role_id_row,
                UserPlatformRole.is_active.is_(True),
            )
            .values(is_active=False)
        )
        await session.flush()

    admin_email = f"p20-admin-{uuid.uuid4().hex[:8]}@example.test"
    boot_user = await bootstrap_platform_admin(
        session,
        email=admin_email,
        full_name="Demo Platform Admin",
        password="VeryStrongAdminPassword123!",
        is_demo=True,
    )
    assert boot_user.email == admin_email
    assert boot_user.email_verified is True

    with pytest.raises(ConflictError):
        await bootstrap_platform_admin(
            session,
            email=f"second-{uuid.uuid4().hex[:8]}@example.test",
            full_name="Second Admin",
            password="VeryStrongAdminPassword123!",
        )

    admin_login = await client.post(
        "/api/v1/auth/login",
        json={"email": admin_email, "password": "VeryStrongAdminPassword123!"},
    )
    assert admin_login.status_code == 200
    admin_tok = admin_login.json()["access_token"]

    # 3. Non-platform_admin roles (ngo_user, human_reviewer, logistics_coordinator, operator, legacy admin) are rejected
    for rname in ("ngo_user", "human_reviewer", "logistics_coordinator", "operator", "admin"):
        tok, _, _ = await _make_user(client, session, f"p20_{rname}", roles=(rname,))
        for endpoint in (
            "/api/v1/admin/overview",
            "/api/v1/admin/users",
            "/api/v1/admin/organisations",
            "/api/v1/admin/roles",
            "/api/v1/admin/audit",
        ):
            r = await client.get(endpoint, headers={"Authorization": f"Bearer {tok}"})
            assert r.status_code == 403, f"Role {rname} unexpectedly accessed {endpoint}"

    # 4. Platform admin can inspect overview, users (no secret fields), and roles
    ov = await client.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {admin_tok}"})
    assert ov.status_code == 200
    assert ov.json()["total_users"] >= 2

    users_res = await client.get(
        f"/api/v1/admin/users?q={donor_email}",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert users_res.status_code == 200
    assert users_res.json()["total"] == 1
    user_payload = users_res.json()["items"][0]
    assert "password_hash" not in user_payload

    roles_res = await client.get("/api/v1/admin/roles", headers={"Authorization": f"Bearer {admin_tok}"})
    assert roles_res.status_code == 200
    reviewer_role = next(r for r in roles_res.json() if r["name"] == "human_reviewer")
    p_admin_role = next(r for r in roles_res.json() if r["name"] == "platform_admin")

    # 5. Self-modification and last-platform_admin protections
    self_assign = await client.post(
        f"/api/v1/admin/users/{boot_user.id}/roles",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"role_name": "operator", "reason": "Self assign test", "confirm": True},
    )
    assert self_assign.status_code == 403

    self_suspend = await client.patch(
        f"/api/v1/admin/users/{boot_user.id}/suspend",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"reason": "Self suspend attempt"},
    )
    assert self_suspend.status_code == 400

    # Even if another platform_admin tries to revoke/suspend the only active platform_admin,
    # test revoking last platform_admin via another helper or check self-revoke 403:
    self_revoke = await client.delete(
        f"/api/v1/admin/users/{boot_user.id}/roles/{p_admin_role['id']}?reason=Self+revoke+attempt",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert self_revoke.status_code == 403

    # 6. Assign & revoke role for donor user -> audited and notified
    assign_res = await client.post(
        f"/api/v1/admin/users/{donor_id}/roles",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"role_name": "human_reviewer", "reason": "Verified reviewer onboarding", "confirm": True},
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["role_name"] == "human_reviewer"

    revoke_res = await client.delete(
        f"/api/v1/admin/users/{donor_id}/roles/{reviewer_role['id']}?reason=Rotation+completed",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert revoke_res.status_code == 200
    assert revoke_res.json()["is_active"] is False

    # 7. Suspend donor -> existing token rejected, login rejected, reactivate preserves unverified/revoked state
    susp_res = await client.patch(
        f"/api/v1/admin/users/{donor_id}/suspend",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"reason": "Policy review hold"},
    )
    assert susp_res.status_code == 200
    assert susp_res.json()["is_active"] is False

    # Existing JWT immediately rejected
    me_after_susp = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {donor_tok}"})
    assert me_after_susp.status_code in (401, 403)

    # New login rejected
    login_after_susp = await client.post(
        "/api/v1/auth/login",
        json={"email": donor_email, "password": "StrongPassword123!"},
    )
    assert login_after_susp.status_code == 403

    # Reactivate donor -> revoked human_reviewer role is NOT auto-restored
    react_res = await client.patch(
        f"/api/v1/admin/users/{donor_id}/reactivate",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"reason": "Policy review cleared"},
    )
    assert react_res.status_code == 200
    assert react_res.json()["is_active"] is True
    assert "human_reviewer" not in react_res.json()["roles"]

    # Unverified user stays unverified after suspend + reactivate
    _, unv_id, _ = await _make_user(client, session, "p20_unver", roles=("donor",), email_verified=False)
    await client.patch(
        f"/api/v1/admin/users/{unv_id}/suspend",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"reason": "Unverified hold"},
    )
    unv_react = await client.patch(
        f"/api/v1/admin/users/{unv_id}/reactivate",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"reason": "Release unverified hold"},
    )
    assert unv_react.status_code == 200
    assert unv_react.json()["email_verified"] is False

    # 8. Organisation management: suspend, reactivate, membership role update
    org = Organisation(name="P20 Test Org", org_type="donor", is_active=True, is_demo=True)
    session.add(org)
    await session.flush()
    mem = OrganisationMembership(organisation_id=org.id, user_id=donor_id, role="staff", is_active=True)
    session.add(mem)
    await session.commit()

    org_susp = await client.patch(
        f"/api/v1/admin/organisations/{org.id}/suspend",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"reason": "Compliance check"},
    )
    assert org_susp.status_code == 200
    assert org_susp.json()["is_active"] is False

    org_react = await client.patch(
        f"/api/v1/admin/organisations/{org.id}/reactivate",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"reason": "Compliance check passed"},
    )
    assert org_react.status_code == 200
    assert org_react.json()["is_active"] is True

    mem_upd = await client.patch(
        f"/api/v1/admin/organisations/{org.id}/memberships/{mem.id}",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"role": "manager", "is_active": True, "reason": "Org manager promotion"},
    )
    assert mem_upd.status_code == 200
    assert mem_upd.json()["role"] == "manager"

    # 9. Audit log and notifications recorded
    audit_res = await client.get(
        f"/api/v1/admin/audit?entity_id={donor_id}",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert audit_res.status_code == 200
    actions = {ev["action"] for ev in audit_res.json()["items"]}
    assert {"platform_role_assigned", "platform_role_revoked", "user_suspended", "user_reactivated"} <= actions

    notifs = (
        await session.execute(select(Notification).where(Notification.recipient_user_id == donor_id))
    ).scalars().all()
    assert len(notifs) >= 3
