"""Integration tests for Phase 18 private binary attachment upload, download, delete, and RBAC."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.database.models import (
    AuditEvent,
    FoodCategory,
    Role,
    SafetyEvidence,
    User,
    UserPlatformRole,
)
from app.database.session import get_db
from app.main import create_app
from app.services.storage import LocalPrivateStorage

pytestmark = pytest.mark.integration

PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"


@pytest.fixture
async def attach_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[AsyncClient, AsyncSession, Path]]:
    test_url = get_settings().database_url.set(database="foodloop_test")
    assert test_url.database == "foodloop_test"
    engine = create_async_engine(test_url, poolclass=NullPool)

    storage = LocalPrivateStorage(tmp_path)
    monkeypatch.setattr("app.services.attachments.get_storage_backend", lambda: storage)

    async with engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)

        async def _override_get_db() -> AsyncIterator[AsyncSession]:
            yield session

        app = create_app()
        app.dependency_overrides[get_db] = _override_get_db
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, session, tmp_path

        await session.close()
        await outer_tx.rollback()
    await engine.dispose()


async def _mk_user(session: AsyncSession, prefix: str, roles: tuple[str, ...] = ("donor",)) -> tuple[User, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.test"
    user = User(
        email=email,
        password_hash=hash_password("StrongPassword123!"),
        full_name=f"User {prefix}",
        is_active=True,
        is_verified=True,
        email_verified=True,
        email_verified_at=datetime.now(timezone.utc),
    )
    session.add(user)
    await session.flush()
    for role_name in roles:
        role = (await session.execute(select(Role).where(Role.name == role_name))).scalar_one()
        session.add(UserPlatformRole(user_id=user.id, role_id=role.id, is_active=True))
    await session.flush()
    tok, _, _ = create_access_token(user.id, roles=list(roles))
    return user, tok


async def test_safety_evidence_upload_download_rbac_audit_and_delete(
    attach_client: tuple[AsyncClient, AsyncSession, Path],
) -> None:
    client, session, storage_root = attach_client
    _, donor_tok = await _mk_user(session, "att_donor", ("donor",))
    _, reviewer_tok = await _mk_user(session, "att_rev", ("human_reviewer",))
    _, outsider_tok = await _mk_user(session, "att_out", ("donor",))

    org_id = (
        await client.post(
            "/api/v1/organisations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={"name": "Attach Donor Org", "org_type": "donor"},
        )
    ).json()["id"]
    loc_id = (
        await client.post(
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
    ).json()["id"]
    cat = (await session.execute(select(FoodCategory).limit(1))).scalar_one()
    now = datetime.now(timezone.utc)
    don_id = (
        await client.post(
            "/api/v1/donations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={
                "donor_organisation_id": org_id,
                "pickup_location_id": loc_id,
                "title": "Attach Bread",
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
    ).json()["id"]
    assert (
        await client.post(
            f"/api/v1/donations/{don_id}/submit",
            headers={"Authorization": f"Bearer {donor_tok}"},
        )
    ).status_code == 200

    # Metadata-only safety evidence still works and starts with [] attachments
    ev_res = await client.post(
        f"/api/v1/donations/{don_id}/safety-evidence",
        headers={"Authorization": f"Bearer {donor_tok}"},
        json={"evidence_type": "packaging_label", "summary": "Batch label"},
    )
    assert ev_res.status_code == 201
    ev_id = ev_res.json()["id"]
    assert (
        await client.get(
            f"/api/v1/safety-evidence/{ev_id}/attachments",
            headers={"Authorization": f"Bearer {donor_tok}"},
        )
    ).json() == []

    # Upload valid PDF twice with same filename -> distinct records, no collision
    up1 = await client.post(
        "/api/v1/attachments/upload",
        headers={"Authorization": f"Bearer {donor_tok}"},
        data={
            "related_entity_type": "safety_evidence",
            "related_entity_id": ev_id,
            "category": "safety_document",
        },
        files={"file": ("label.pdf", PDF_BYTES, "application/pdf")},
    )
    assert up1.status_code == 201, up1.text
    att1 = up1.json()
    assert "storage_key" not in att1
    assert att1["sha256_checksum"] == hashlib.sha256(PDF_BYTES).hexdigest()

    up2 = await client.post(
        "/api/v1/attachments/upload",
        headers={"Authorization": f"Bearer {donor_tok}"},
        data={
            "related_entity_type": "safety_evidence",
            "related_entity_id": ev_id,
            "category": "safety_document",
        },
        files={"file": ("label.pdf", PDF_BYTES, "application/pdf")},
    )
    assert up2.status_code == 201
    assert up2.json()["id"] != att1["id"]

    # Confirm upload alone did NOT approve donation safety
    don_after = (
        await client.get(
            f"/api/v1/donations/{don_id}",
            headers={"Authorization": f"Bearer {donor_tok}"},
        )
    ).json()
    assert don_after["status"] == "submitted"

    # Authorised reviewer can list and download
    rev_list = await client.get(
        f"/api/v1/safety-evidence/{ev_id}/attachments",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
    )
    assert rev_list.status_code == 200
    assert len(rev_list.json()) == 2

    dl = await client.get(
        f"/api/v1/attachments/{att1['id']}/download",
        headers={"Authorization": f"Bearer {reviewer_tok}"},
    )
    assert dl.status_code == 200
    assert dl.content == PDF_BYTES
    assert "attachment;" in dl.headers["content-disposition"]
    assert dl.headers["x-content-type-options"] == "nosniff"

    # Unrelated outsider cannot view, download, or delete (403)
    assert (
        await client.get(
            f"/api/v1/attachments/{att1['id']}/download",
            headers={"Authorization": f"Bearer {outsider_tok}"},
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/attachments/{att1['id']}",
            headers={"Authorization": f"Bearer {outsider_tok}"},
        )
    ).status_code == 403

    # Reviewer cannot delete donor's attachment (403)
    assert (
        await client.delete(
            f"/api/v1/attachments/{att1['id']}",
            headers={"Authorization": f"Bearer {reviewer_tok}"},
        )
    ).status_code == 403

    # Donor deletes att1 -> metadata soft-deleted, file removed, audit event created
    del_res = await client.delete(
        f"/api/v1/attachments/{att1['id']}",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert del_res.status_code == 200
    assert (
        await client.get(
            f"/api/v1/attachments/{att1['id']}",
            headers={"Authorization": f"Bearer {donor_tok}"},
        )
    ).status_code == 404

    audit_actions = set(
        (
            await session.execute(
                select(AuditEvent.action).where(
                    AuditEvent.entity_type == "attachment",
                    AuditEvent.entity_id == uuid.UUID(att1["id"]),
                )
            )
        )
        .scalars()
        .all()
    )
    assert audit_actions == {"attachment_uploaded", "attachment_deleted"}
    # Only att2 remains on disk
    remaining_files = [p for p in storage_root.rglob("*") if p.is_file()]
    assert len(remaining_files) == 1


async def test_orphan_cleanup_on_db_commit_failure(
    attach_client: tuple[AsyncClient, AsyncSession, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, session, storage_root = attach_client
    _, donor_tok = await _mk_user(session, "orphan_donor", ("donor",))
    org_id = (
        await client.post(
            "/api/v1/organisations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={"name": "Orphan Org", "org_type": "donor"},
        )
    ).json()["id"]
    loc_id = (
        await client.post(
            f"/api/v1/organisations/{org_id}/locations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={
                "label": "Main",
                "address_line_1": "1 St",
                "city": "Bengaluru",
                "latitude": "12.971600",
                "longitude": "77.594600",
            },
        )
    ).json()["id"]
    cat = (await session.execute(select(FoodCategory).limit(1))).scalar_one()
    now = datetime.now(timezone.utc)
    don_id = (
        await client.post(
            "/api/v1/donations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={
                "donor_organisation_id": org_id,
                "pickup_location_id": loc_id,
                "title": "Orphan Test",
                "pickup_window_start": (now + timedelta(hours=1)).isoformat(),
                "pickup_window_end": (now + timedelta(hours=4)).isoformat(),
                "items": [
                    {
                        "food_category_id": str(cat.id),
                        "name": "Items",
                        "quantity": "5.00",
                        "unit": "kg",
                        "estimated_weight_kg": "5.00",
                        "storage_requirement": "ambient",
                    }
                ],
            },
        )
    ).json()["id"]

    async def _boom() -> None:
        raise RuntimeError("Simulated DB commit failure")

    monkeypatch.setattr(session, "commit", _boom)

    res = await client.post(
        "/api/v1/attachments/upload",
        headers={"Authorization": f"Bearer {donor_tok}"},
        data={
            "related_entity_type": "donation",
            "related_entity_id": don_id,
            "category": "supporting_document",
        },
        files={"file": ("photo.jpg", JPEG_BYTES, "image/jpeg")},
    )
    assert res.status_code == 500
    assert [p for p in storage_root.rglob("*") if p.is_file()] == []


async def test_delivery_confirmation_attachment_integration(
    attach_client: tuple[AsyncClient, AsyncSession, Path],
) -> None:
    client, session, _ = attach_client
    _, donor_tok = await _mk_user(session, "pod_donor", ("donor",))
    _, ngo_tok = await _mk_user(session, "pod_ngo", ("ngo_user",))
    _, ops_tok = await _mk_user(session, "pod_ops", ("operator",))

    dorg = (
        await client.post(
            "/api/v1/organisations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={"name": "POD Donor", "org_type": "donor"},
        )
    ).json()["id"]
    dloc = (
        await client.post(
            f"/api/v1/organisations/{dorg}/locations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={
                "label": "Dock",
                "address_line_1": "1 St",
                "city": "Bengaluru",
                "latitude": "12.971600",
                "longitude": "77.594600",
            },
        )
    ).json()["id"]
    norg = (
        await client.post(
            "/api/v1/organisations",
            headers={"Authorization": f"Bearer {ngo_tok}"},
            json={"name": "POD NGO", "org_type": "ngo"},
        )
    ).json()["id"]
    ngo_id = (
        await client.post(
            "/api/v1/ngos",
            headers={"Authorization": f"Bearer {ngo_tok}"},
            json={"organisation_id": norg, "ngo_type": "food_bank"},
        )
    ).json()["id"]

    cat = (await session.execute(select(FoodCategory).limit(1))).scalar_one()
    now = datetime.now(timezone.utc)
    don_id = (
        await client.post(
            "/api/v1/donations",
            headers={"Authorization": f"Bearer {donor_tok}"},
            json={
                "donor_organisation_id": dorg,
                "pickup_location_id": dloc,
                "title": "POD Meals",
                "pickup_window_start": (now + timedelta(hours=1)).isoformat(),
                "pickup_window_end": (now + timedelta(hours=4)).isoformat(),
                "items": [
                    {
                        "food_category_id": str(cat.id),
                        "name": "Meals",
                        "quantity": "12.00",
                        "unit": "kg",
                        "estimated_weight_kg": "12.00",
                        "storage_requirement": "ambient",
                    }
                ],
            },
        )
    ).json()["id"]

    conf_res = await client.post(
        "/api/v1/verifications/delivery-confirmations",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "donation_id": don_id,
            "ngo_profile_id": ngo_id,
            "confirmation_type": "delivery",
            "received_weight_kg": "12.00",
            "confirmed_at": now.isoformat(),
        },
    )
    assert conf_res.status_code == 201, conf_res.text
    conf_id = conf_res.json()["id"]

    up = await client.post(
        "/api/v1/attachments/upload",
        headers={"Authorization": f"Bearer {ngo_tok}"},
        data={
            "related_entity_type": "delivery_confirmation",
            "related_entity_id": conf_id,
            "category": "delivery_photo",
        },
        files={"file": ("delivery.jpg", JPEG_BYTES, "image/jpeg")},
    )
    assert up.status_code == 201, up.text
    att_id = up.json()["id"]

    listed = await client.get(
        f"/api/v1/delivery-confirmations/{conf_id}/attachments",
        headers={"Authorization": f"Bearer {donor_tok}"},
    )
    assert listed.status_code == 200
    assert [a["id"] for a in listed.json()] == [att_id]
