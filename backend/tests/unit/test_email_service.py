"""Unit tests for the transactional email service and verification token hashing."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import pytest

from app.services.auth import generate_verification_token, hash_verification_token
from app.services.email import EmailDeliveryError, _build_verification_message, send_verification_email


def test_verification_token_is_random_and_sha256_hashed() -> None:
    raw1, hash1 = generate_verification_token()
    raw2, hash2 = generate_verification_token()
    assert raw1 != raw2
    assert hash1 != raw1
    assert len(hash1) == 64
    assert hash_verification_token(raw1) == hash1


def test_build_verification_message_escapes_html_and_includes_alternatives() -> None:
    msg = _build_verification_message(
        to_email="alice@example.test",
        full_name='<script>alert("xss")</script> Alice',
        verification_url="http://localhost:5174/verify-email?token=tok123&x=1",
        expires_hours=24,
        smtp_from="noreply@foodloop.local",
    )
    assert msg["Subject"] == "Verify your FoodLoop AI email address"
    assert msg["To"] == "alice@example.test"
    assert msg.is_multipart()

    text_part = msg.get_body(preferencelist=("plain",))
    html_part = msg.get_body(preferencelist=("html",))
    assert text_part is not None and html_part is not None

    text_content = text_part.get_content()
    html_content = html_part.get_content()
    assert "FoodLoop AI" in text_content
    assert "24 hours" in text_content
    assert "http://localhost:5174/verify-email?token=tok123&x=1" in text_content

    assert "FoodLoop AI" in html_content
    assert "24 hours" in html_content
    assert "<script>" not in html_content
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html_content


@pytest.mark.asyncio
async def test_send_verification_email_handles_smtp_failure_without_logging_token(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_token = "super_secret_verification_token_xyz"
    verification_url = f"http://localhost:5174/verify-email?token={secret_token}"

    def _fail_smtp(msg: EmailMessage) -> None:
        raise smtplib.SMTPConnectError(421, "SMTP unavailable")

    monkeypatch.setattr("app.services.email._send_smtp_sync", _fail_smtp)
    caplog.set_level(logging.WARNING)

    with pytest.raises(EmailDeliveryError):
        await send_verification_email(
            to_email="alice@example.test",
            full_name="Alice",
            verification_url=verification_url,
            expires_hours=24,
        )

    assert secret_token not in caplog.text
    assert verification_url not in caplog.text
