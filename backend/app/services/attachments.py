"""Attachment service: access control, chunked upload, orphan cleanup, download, and soft delete."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_user_organisation_ids
from app.core.config import get_settings
from app.core.errors import BadRequestError, ForbiddenError, NotFoundError
from app.database.models import (
    Attachment,
    AuditEvent,
    DeliveryConfirmation,
    Donation,
    MatchDecision,
    MatchingCandidate,
    MatchingRequest,
    NgoProfile,
    SafetyEvidence,
)
from app.database.models.attachments import ATTACHMENT_CATEGORIES, ATTACHMENT_ENTITY_TYPES
from app.services.storage import (
    generate_storage_key,
    get_storage_backend,
    validate_upload_bytes,
)

_PLATFORM_EVIDENCE_ROLES = (
    "admin",
    "operator",
    "human_reviewer",
    "verifier",
    "logistics_coordinator",
)


async def _get_assigned_ngo_org_ids(db: AsyncSession, donation_id: uuid.UUID) -> set[uuid.UUID]:
    stmt = (
        select(NgoProfile.organisation_id)
        .join(MatchingCandidate, MatchingCandidate.ngo_profile_id == NgoProfile.id)
        .join(MatchDecision, MatchDecision.candidate_id == MatchingCandidate.id)
        .join(MatchingRequest, MatchingRequest.id == MatchDecision.matching_request_id)
        .where(
            MatchingRequest.donation_id == donation_id,
            MatchDecision.outcome == "accepted",
        )
    )
    return set((await db.execute(stmt)).scalars().all())


async def _authorize_entity_access(
    db: AsyncSession,
    current: AuthenticatedUser,
    related_entity_type: str,
    related_entity_id: uuid.UUID,
) -> uuid.UUID | None:
    """Verify `current` may access `related_entity_type:related_entity_id` and return owning org_id."""
    if related_entity_type not in ATTACHMENT_ENTITY_TYPES:
        raise BadRequestError("Invalid related_entity_type", code="invalid_entity_type")

    allowed_org_ids: set[uuid.UUID] = set()
    owning_org_id: uuid.UUID | None = None

    if related_entity_type == "safety_evidence":
        ev = (
            await db.execute(select(SafetyEvidence).where(SafetyEvidence.id == related_entity_id))
        ).scalar_one_or_none()
        if ev is None:
            raise NotFoundError("Safety evidence record not found")
        donation = (
            await db.execute(select(Donation).where(Donation.id == ev.donation_id))
        ).scalar_one()
        owning_org_id = donation.donor_organisation_id
        allowed_org_ids.add(donation.donor_organisation_id)
        allowed_org_ids.update(await _get_assigned_ngo_org_ids(db, donation.id))

    elif related_entity_type == "delivery_confirmation":
        conf = (
            await db.execute(
                select(DeliveryConfirmation).where(DeliveryConfirmation.id == related_entity_id)
            )
        ).scalar_one_or_none()
        if conf is None:
            raise NotFoundError("Delivery confirmation record not found")
        donation = (
            await db.execute(select(Donation).where(Donation.id == conf.donation_id))
        ).scalar_one()
        ngo = (
            await db.execute(select(NgoProfile).where(NgoProfile.id == conf.ngo_profile_id))
        ).scalar_one()
        owning_org_id = ngo.organisation_id
        allowed_org_ids.add(donation.donor_organisation_id)
        allowed_org_ids.add(ngo.organisation_id)

    else:  # donation
        donation = (
            await db.execute(select(Donation).where(Donation.id == related_entity_id))
        ).scalar_one_or_none()
        if donation is None:
            raise NotFoundError("Donation not found")
        owning_org_id = donation.donor_organisation_id
        allowed_org_ids.add(donation.donor_organisation_id)
        allowed_org_ids.update(await _get_assigned_ngo_org_ids(db, donation.id))

    if current.has_any_role(*_PLATFORM_EVIDENCE_ROLES):
        return owning_org_id

    user_orgs = set(await get_user_organisation_ids(db, current.user.id))
    if user_orgs & allowed_org_ids:
        return owning_org_id

    raise ForbiddenError("You are not authorised to access attachments for this record", code="attachment_access_denied")


async def _read_upload_bounded(upload: UploadFile) -> bytes:
    """Read upload stream in 64 KB chunks, aborting early if max_upload_bytes is exceeded."""
    settings = get_settings()
    max_bytes = settings.max_upload_bytes
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise BadRequestError(
                f"Uploaded file exceeds maximum allowed size of {settings.max_upload_mb} MB",
                code="file_too_large",
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def upload_attachment(
    db: AsyncSession,
    current: AuthenticatedUser,
    *,
    file: UploadFile,
    related_entity_type: str,
    related_entity_id: uuid.UUID,
    category: str,
) -> Attachment:
    """Validate, privately store, and record metadata for a binary attachment."""
    if category not in ATTACHMENT_CATEGORIES:
        raise BadRequestError("Invalid attachment category", code="invalid_category")

    owning_org_id = await _authorize_entity_access(db, current, related_entity_type, related_entity_id)

    raw_bytes = await _read_upload_bounded(file)
    safe_name, verified_mime, ext = validate_upload_bytes(
        data=raw_bytes,
        raw_filename=file.filename,
        declared_content_type=file.content_type,
    )

    storage = get_storage_backend()
    storage_key = generate_storage_key(category, ext)
    stored = storage.save(storage_key, raw_bytes)

    attachment = Attachment(
        original_filename=safe_name,
        storage_key=stored.storage_key,
        mime_type=verified_mime,
        file_extension=ext,
        file_size_bytes=stored.file_size_bytes,
        sha256_checksum=stored.sha256_checksum,
        uploader_user_id=current.user.id,
        organisation_id=owning_org_id,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        category=category,
    )
    db.add(attachment)
    try:
        await db.flush()
        db.add(
            AuditEvent(
                entity_type="attachment",
                entity_id=attachment.id,
                action="attachment_uploaded",
                actor_type="user",
                actor_user_id=current.user.id,
                reason=f"Uploaded {verified_mime} attachment ({stored.file_size_bytes} bytes)",
                after_state={
                    "related_entity_type": related_entity_type,
                    "related_entity_id": str(related_entity_id),
                    "category": category,
                    "sha256_checksum": stored.sha256_checksum,
                },
            )
        )
        await db.commit()
    except Exception:
        await db.rollback()
        storage.delete(storage_key)
        raise

    await db.refresh(attachment)
    return attachment


async def get_attachment_for_user(
    db: AsyncSession,
    current: AuthenticatedUser,
    attachment_id: uuid.UUID,
) -> Attachment:
    """Load an active attachment and enforce entity-level access control."""
    attachment = (
        await db.execute(
            select(Attachment).where(
                Attachment.id == attachment_id,
                Attachment.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if attachment is None:
        raise NotFoundError("Attachment not found")

    await _authorize_entity_access(
        db,
        current,
        attachment.related_entity_type,
        attachment.related_entity_id,
    )
    return attachment


async def download_attachment_bytes(
    db: AsyncSession,
    current: AuthenticatedUser,
    attachment_id: uuid.UUID,
) -> tuple[Attachment, bytes]:
    """Retrieve attachment metadata and binary contents for an authorised user."""
    attachment = await get_attachment_for_user(db, current, attachment_id)
    storage = get_storage_backend()
    data = storage.read(attachment.storage_key)
    return attachment, data


async def list_entity_attachments(
    db: AsyncSession,
    current: AuthenticatedUser,
    related_entity_type: str,
    related_entity_id: uuid.UUID,
) -> list[Attachment]:
    """List active attachments linked to a safety evidence, delivery confirmation, or donation."""
    await _authorize_entity_access(db, current, related_entity_type, related_entity_id)
    stmt = (
        select(Attachment)
        .where(
            Attachment.related_entity_type == related_entity_type,
            Attachment.related_entity_id == related_entity_id,
            Attachment.deleted_at.is_(None),
        )
        .order_by(Attachment.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def delete_attachment(
    db: AsyncSession,
    current: AuthenticatedUser,
    attachment_id: uuid.UUID,
) -> None:
    """Soft-delete an attachment and remove its binary file only after DB commit succeeds."""
    attachment = await get_attachment_for_user(db, current, attachment_id)

    is_uploader = attachment.uploader_user_id == current.user.id
    is_privileged = current.has_any_role("admin", "operator")
    user_orgs = set(await get_user_organisation_ids(db, current.user.id))
    is_org_member = attachment.organisation_id is not None and attachment.organisation_id in user_orgs

    if not (is_uploader or is_privileged or is_org_member):
        raise ForbiddenError("You are not permitted to delete this attachment", code="attachment_delete_denied")

    storage_key = attachment.storage_key
    attachment.deleted_at = datetime.now(timezone.utc)
    db.add(
        AuditEvent(
            entity_type="attachment",
            entity_id=attachment.id,
            action="attachment_deleted",
            actor_type="user",
            actor_user_id=current.user.id,
            reason="Attachment soft-deleted by authorised user",
            before_state={"original_filename": attachment.original_filename, "sha256_checksum": attachment.sha256_checksum},
        )
    )
    await db.commit()

    # Only delete the stored file after the database transaction commits cleanly.
    storage = get_storage_backend()
    storage.delete(storage_key)
