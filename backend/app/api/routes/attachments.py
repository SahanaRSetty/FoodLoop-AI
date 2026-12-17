"""Authenticated binary attachment upload, listing, download, and deletion routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.schemas.attachments import AttachmentCategory, AttachmentEntityType, AttachmentResponse
from app.schemas.common import MessageResponse
from app.services.attachments import (
    delete_attachment,
    download_attachment_bytes,
    get_attachment_for_user,
    list_entity_attachments,
    upload_attachment,
)

router = APIRouter(tags=["Attachments"])


@router.post("/attachments/upload", response_model=AttachmentResponse, status_code=status.HTTP_201_CREATED)
async def upload_binary_attachment(
    file: UploadFile = File(...),
    related_entity_type: AttachmentEntityType = Form(...),
    related_entity_id: uuid.UUID = Form(...),
    category: AttachmentCategory = Form(...),
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AttachmentResponse:
    """Upload a validated binary file (PDF, JPEG, PNG, WebP) to private storage."""
    attachment = await upload_attachment(
        db,
        current,
        file=file,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        category=category,
    )
    return AttachmentResponse.model_validate(attachment)


@router.get("/attachments/{attachment_id}", response_model=AttachmentResponse)
async def get_attachment_metadata(
    attachment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AttachmentResponse:
    """Retrieve safe metadata for an authorised attachment."""
    attachment = await get_attachment_for_user(db, current, attachment_id)
    return AttachmentResponse.model_validate(attachment)


@router.get("/attachments/{attachment_id}/download")
async def download_attachment(
    attachment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Securely download an authorised attachment with safe Content-Disposition headers."""
    attachment, data = await download_attachment_bytes(db, current, attachment_id)
    safe_filename = attachment.original_filename.replace('"', "")
    return Response(
        content=data,
        media_type=attachment.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/attachments/{attachment_id}", response_model=MessageResponse)
async def remove_attachment(
    attachment_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    """Delete an attachment when authorised (uploader, owning org member, or admin/operator)."""
    await delete_attachment(db, current, attachment_id)
    return MessageResponse(message="Attachment deleted")


@router.get("/safety-evidence/{evidence_id}/attachments", response_model=list[AttachmentResponse])
async def list_safety_evidence_attachments(
    evidence_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AttachmentResponse]:
    """List attachments associated with a safety evidence record."""
    rows = await list_entity_attachments(db, current, "safety_evidence", evidence_id)
    return [AttachmentResponse.model_validate(r) for r in rows]


@router.get("/delivery-confirmations/{confirmation_id}/attachments", response_model=list[AttachmentResponse])
async def list_delivery_confirmation_attachments(
    confirmation_id: uuid.UUID,
    current: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AttachmentResponse]:
    """List attachments associated with a delivery confirmation record."""
    rows = await list_entity_attachments(db, current, "delivery_confirmation", confirmation_id)
    return [AttachmentResponse.model_validate(r) for r in rows]
