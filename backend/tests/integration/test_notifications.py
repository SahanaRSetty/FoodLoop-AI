"""Integration tests for Phase 17 notifications, preferences, ownership, workflow triggers, and email."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.errors import BadRequestError
from app.core.security import create_access_token, hash_password
from app.database.models import FoodCategory, Notification, Role, User, UserPlatformRole
from app.database.session import get_db
from app.main import create_app
from app.services.email import EmailDeliveryError
from app.services.notifications import (
    create_notifications_for_users,
    dispatch_notification_emails,
    sanitize_metadata,
    validate_action_url,
)

pytestmark = pytest.mark.integration


@pytest.fixture
async def notif_client(
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[AsyncClient, AsyncSession, list[dict]]]:
    test_url = get_settings().database_url.set(database="foodloop_test")
    assert test_url.database == "foodloop_test"
    engine = create_async_engine(test_url, poolclass=NullPool)

    sent_emails: list[dict] = []

    async def _mock_notif_email(**kwargs) -> None:
        sent_emails.append(kwargs)

    monkeypatch.setattr("app.services.notifications.send_notification_email", _mock_notif_email)

    async with engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)

        async def _override_get_db() -> AsyncIterator[AsyncSession]:
            yield session

        app = create_app()
        app.dependency_overrides[get_db] = _override_get_db
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, session, sent_emails

        await session.close()
        await outer_tx.rollback()
    await engine.dispose()


async def _create_verified_user(
    session: AsyncSession,
    prefix: str,
    *,
    roles: tuple[str, ...] = ("donor",),
    email_verified: bool = True,
) -> tuple[User, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.test"
    user = User(
        email=email,
        password_hash=hash_password("StrongPassword123!"),
        full_name=f"User {prefix}",
        is_active=True,
        is_verified=email_verified,
        email_verified=email_verified,
        email_verified_at=datetime.now(timezone.utc) if email_verified else None,
    )
    session.add(user)
    await session.flush()
    for role_name in roles:
        role = (await session.execute(select(Role).where(Role.name == role_name))).scalar_one()
        session.add(UserPlatformRole(user_id=user.id, role_id=role.id, is_active=True))
    await session.flush()
    token, _, _ = create_access_token(user.id, roles=list(roles))
    return user, token


def test_action_url_and_metadata_sanitization() -> None:
    assert validate_action_url("/donations") == "/donations"
    assert validate_action_url("/logistics?tab=pending") == "/logistics?tab=pending"
    assert validate_action_url(None) is None

    for bad in ("https://evil.example/phish", "//evil.example", "javascript:alert(1)", "donations"):
        with pytest.raises(BadRequestError):
            validate_action_url(bad)

    cleaned = sanitize_metadata(
        {
            "donation_id": "abc",
            "raw_token": "secret123",
            "password": "pw",
            "nested": {"api_key": "k", "status": "ok"},
        }
    )
    assert cleaned == {"donation_id": "abc", "nested": {"status": "ok"}}


async def test_notification_crud_ownership_pagination_and_deduplication(
    notif_client: tuple[AsyncClient, AsyncSession, list[dict]],
) -> None:
    client, session, _ = notif_client
    u1, tok1 = await _create_verified_user(session, "owner1")
    _, tok2 = await _create_verified_user(session, "other2")

    # Unauthenticated access rejected
    assert (await client.get("/api/v1/notifications")).status_code == 401

    # Create two notifications + duplicate event_key for u1
    ids1 = await create_notifications_for_users(
        session,
        recipient_user_ids=[u1.id],
        notification_type="donation_created",
        category="donations",
        title="Donation Created",
        message="Draft donation created.",
        event_key="evt-dup-1",
        action_url="/donations",
        metadata={"donation_id": "d1", "secret_token": "must_strip"},
    )
    ids_dup = await create_notifications_for_users(
        session,
        recipient_user_ids=[u1.id],
        notification_type="donation_created",
        category="donations",
        title="Donation Created",
        message="Draft donation created.",
        event_key="evt-dup-1",
        action_url="/donations",
    )
    ids2 = await create_notifications_for_users(
        session,
        recipient_user_ids=[u1.id],
        notification_type="safety_review_required",
        category="food_safety",
        title="Safety Review Needed",
        message="Please review donation.",
        event_key="evt-safety-2",
        action_url="/donations",
    )
    await session.commit()

    assert len(ids1) == 1
    assert ids_dup == []  # Duplicate prevented
    assert len(ids2) == 1

    # List, filter, and unread count
    list_res = await client.get(
        "/api/v1/notifications?limit=1&offset=0",
        headers={"Authorization": f"Bearer {tok1}"},
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 2
    assert list_res.json()["unread_count"] == 2
    assert len(list_res.json()["items"]) == 1

    cat_res = await client.get(
        "/api/v1/notifications?category=donations",
        headers={"Authorization": f"Bearer {tok1}"},
    )
    assert cat_res.status_code == 200
    assert cat_res.json()["total"] == 1
    assert cat_res.json()["items"][0]["metadata"] == {"donation_id": "d1"}

    # Invalid category filter -> 422
    assert (
        await client.get(
            "/api/v1/notifications?category=invalid_cat",
            headers={"Authorization": f"Bearer {tok1}"},
        )
    ).status_code == 422

    # Cross-user access blocked -> 403
    notif_id = ids1[0]
    assert (
        await client.patch(
            f"/api/v1/notifications/{notif_id}/read",
            headers={"Authorization": f"Bearer {tok2}"},
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/notifications/{notif_id}",
            headers={"Authorization": f"Bearer {tok2}"},
        )
    ).status_code == 403

    # Mark one read -> unread_count decreases to 1
    read_res = await client.patch(
        f"/api/v1/notifications/{notif_id}/read",
        headers={"Authorization": f"Bearer {tok1}"},
    )
    assert read_res.status_code == 200
    assert read_res.json()["is_read"] is True
    cnt_res = await client.get(
        "/api/v1/notifications/unread-count",
        headers={"Authorization": f"Bearer {tok1}"},
    )
    assert cnt_res.json()["unread_count"] == 1

    # Mark all read -> 0 unread
    all_res = await client.patch(
        "/api/v1/notifications/read-all",
        headers={"Authorization": f"Bearer {tok1}"},
    )
    assert all_res.status_code == 200
    assert all_res.json()["marked_count"] == 1

    # Dismiss notification
    del_res = await client.delete(
        f"/api/v1/notifications/{notif_id}",
        headers={"Authorization": f"Bearer {tok1}"},
    )
    assert del_res.status_code == 200
    assert (
        await client.delete(
            f"/api/v1/notifications/{notif_id}",
            headers={"Authorization": f"Bearer {tok1}"},
        )
    ).status_code == 404


async def test_preferences_email_enforcement_and_smtp_failure_handling(
    notif_client: tuple[AsyncClient, AsyncSession, list[dict]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session, sent_emails = notif_client
    verified_user, tok = await _create_verified_user(session, "prefs")

    # Defaults: in_app=True, email=False
    pref_res = await client.get(
        "/api/v1/notifications/preferences",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert pref_res.status_code == 200
    prefs = pref_res.json()
    assert prefs["in_app_enabled"] is True
    assert prefs["email_enabled"] is False

    # With email disabled by default, no email is sent
    nid_no_email = await create_notifications_for_users(
        session,
        recipient_user_ids=[verified_user.id],
        notification_type="donation_created",
        category="donations",
        title="No Email Yet",
        message="Email disabled by default.",
        event_key="evt-no-email",
    )
    await session.commit()
    await dispatch_notification_emails(session, nid_no_email)
    assert len(sent_emails) == 0

    # Enable email notifications and disable donations category
    upd_res = await client.put(
        "/api/v1/notifications/preferences",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "in_app_enabled": True,
            "email_enabled": True,
            "donations_enabled": False,
            "food_safety_enabled": True,
            "ngo_matching_enabled": True,
            "logistics_enabled": True,
            "verification_enabled": True,
            "ai_agents_enabled": True,
            "account_security_enabled": False,
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["email_enabled"] is True

    # Donations suppressed, but security-critical account event is NOT suppressed
    suppressed = await create_notifications_for_users(
        session,
        recipient_user_ids=[verified_user.id],
        notification_type="donation_created",
        category="donations",
        title="Suppressed",
        message="Should be suppressed.",
        event_key="evt-suppressed",
    )
    assert suppressed == []

    sec_ids = await create_notifications_for_users(
        session,
        recipient_user_ids=[verified_user.id],
        notification_type="email_verified",
        category="account",
        title="Security Notice",
        message="Security update.",
        event_key="evt-sec-1",
        is_security_critical=True,
    )
    await session.commit()
    await dispatch_notification_emails(session, sec_ids)
    assert len(sent_emails) == 1

    # SMTP failure retains in-app notification with email_sent=False
    async def _fail_email(**kwargs) -> None:
        raise EmailDeliveryError("SMTP down")

    monkeypatch.setattr("app.services.notifications.send_notification_email", _fail_email)
    fail_ids = await create_notifications_for_users(
        session,
        recipient_user_ids=[verified_user.id],
        notification_type="safety_review_completed",
        category="food_safety",
        title="Safety Review",
        message="Review completed.",
        event_key="evt-smtp-fail",
    )
    await session.commit()
    await dispatch_notification_emails(session, fail_ids)

    row = (await session.execute(select(Notification).where(Notification.id == fail_ids[0]))).scalar_one()
    assert row.email_sent is False


async def test_workflow_notifications_for_donation_submission_and_safety_review(
    notif_client: tuple[AsyncClient, AsyncSession, list[dict]],
) -> None:
    client, session, _ = notif_client
    donor, donor_tok = await _create_verified_user(session, "wf_donor", roles=("donor",))
    reviewer, reviewer_tok = await _create_verified_user(session, "wf_rev", roles=("human_reviewer",))

    org_res = await client.post(
        "/api/v1/organisations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"name": "Notif Donor Org", "org_type": "donor"},
    )
    assert org_res.status_code == 201
    org_id = org_res.json()["id"]

    loc_res = await client.post(
        f"/api/v1/organisations/{org_id}/locations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "label": "Kitchen",
            "address_line_1": "10 Main St",
            "city": "Bengaluru",
            "latitude": "12.971600",
            "longitude": "77.594600",
        },
    )
    assert loc_res.status_code == 201
    loc_id = loc_res.json()["id"]

    cat = (await session.execute(select(FoodCategory).limit(1))).scalar_one()
    now = datetime.now(timezone.utc)
    don_res = await client.post(
        "/api/v1/donations",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={
            "donor_organisation_id": org_id,
            "pickup_location_id": loc_id,
            "title": "Evening Bread",
            "pickup_window_start": (now + timedelta(hours=1)).isoformat(),
            "pickup_window_end": (now + timedelta(hours=4)).isoformat(),
            "items": [
                {
                    "food_category_id": str(cat.id),
                    "name": "Bread",
                    "quantity": "10.00",
                    "unit": "kg",
                    "estimated_weight_kg": "10.00",
                    "storage_requirement": "ambient",
                }
            ],
        },
    )
    assert don_res.status_code == 201
    donation_id = don_res.json()["id"]

    # Donor receives donation_created notification
    donor_notifs = await client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert any(n["notification_type"] == "donation_created" for n in donor_notifs.json()["items"])

    # Submit donation -> reviewer receives safety_review_required notification
    sub_res = await client.post(
        f"/api/v1/donations/{donation_id}/submit",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert sub_res.status_code == 200

    rev_notifs = await client.get(
        "/api/v1/notifications?category=food_safety",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
    )
    assert any(n["notification_type"] == "safety_review_required" for n in rev_notifs.json()["items"])
