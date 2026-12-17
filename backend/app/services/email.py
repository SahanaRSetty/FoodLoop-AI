"""Transactional email delivery service using configured SMTP (Mailpit for local dev)."""

from __future__ import annotations

import asyncio
import html
import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmailDeliveryError(Exception):
    """Raised when an email cannot be handed off to the configured SMTP server."""


def build_verification_url(raw_token: str) -> str:
    """Construct the frontend email-verification link for a raw verification token."""
    settings = get_settings()
    base = settings.frontend_base_url.rstrip("/")
    return f"{base}/verify-email?token={raw_token}"


def _build_verification_message(
    *,
    to_email: str,
    full_name: str,
    verification_url: str,
    expires_hours: int,
    smtp_from: str,
) -> EmailMessage:
    safe_name = html.escape(full_name.strip() or "there", quote=True)
    safe_url = html.escape(verification_url, quote=True)

    msg = EmailMessage()
    msg["Subject"] = "Verify your FoodLoop AI email address"
    msg["From"] = smtp_from
    msg["To"] = to_email

    text_body = (
        f"Hello {full_name.strip() or 'there'},\n\n"
        "Thank you for registering with FoodLoop AI.\n"
        "Please verify your email address by opening the link below:\n\n"
        f"{verification_url}\n\n"
        f"This verification link expires in {expires_hours} hours and can only be used once.\n"
        "If you did not create a FoodLoop AI account, you can safely ignore this message.\n"
    )
    html_body = (
        "<!DOCTYPE html>"
        "<html lang=\"en\">"
        "<body style=\"font-family: Arial, sans-serif; color: #1b2a22; background-color: #faf7f0; padding: 24px;\">"
        "<div style=\"max-width: 560px; margin: 0 auto; background: #ffffff; border: 1px solid #d9e2dc; "
        "border-radius: 8px; padding: 24px;\">"
        "<h2 style=\"color: #1b4332; margin-top: 0;\">FoodLoop AI — Verify Your Email</h2>"
        f"<p>Hello {safe_name},</p>"
        "<p>Thank you for registering with <strong>FoodLoop AI</strong>. "
        "Please confirm your email address to activate sign-in access:</p>"
        f"<p style=\"margin: 24px 0;\">"
        f"<a href=\"{safe_url}\" style=\"display: inline-block; background-color: #1b4332; color: #ffffff; "
        "text-decoration: none; padding: 12px 20px; border-radius: 6px; font-weight: 600;\">"
        "Verify Email Address</a></p>"
        f"<p style=\"font-size: 13px; color: #4a5568;\">This link expires in <strong>{expires_hours} hours</strong> "
        "and can only be used once.</p>"
        "<p style=\"font-size: 12px; color: #64748b;\">If the button does not work, copy and paste this link "
        f"into your browser:<br /><span>{safe_url}</span></p>"
        "<p style=\"font-size: 12px; color: #64748b; margin-bottom: 0;\">"
        "If you did not create this account, you can safely ignore this email.</p>"
        "</div>"
        "</body>"
        "</html>"
    )

    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    return msg


def _send_smtp_sync(msg: EmailMessage) -> None:
    settings = get_settings()
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        username = settings.smtp_username.strip()
        password = settings.smtp_password.get_secret_value()
        if username and password:
            smtp.login(username, password)
        smtp.send_message(msg)


async def send_verification_email(
    *,
    to_email: str,
    full_name: str,
    verification_url: str,
    expires_hours: int,
) -> None:
    """Send an HTML + plain-text verification email. Never logs tokens or verification URLs."""
    settings = get_settings()
    msg = _build_verification_message(
        to_email=to_email,
        full_name=full_name,
        verification_url=verification_url,
        expires_hours=expires_hours,
        smtp_from=settings.smtp_from,
    )
    try:
        await asyncio.to_thread(_send_smtp_sync, msg)
    except (smtplib.SMTPException, OSError, TimeoutError) as exc:
        logger.warning(
            "SMTP verification email delivery failed via %s:%s (%s)",
            settings.smtp_host,
            settings.smtp_port,
            type(exc).__name__,
        )
        raise EmailDeliveryError("Failed to deliver verification email") from exc


def _build_notification_message(
    *,
    to_email: str,
    full_name: str,
    title: str,
    message: str,
    category: str,
    action_url: str | None,
    smtp_from: str,
    frontend_base_url: str,
) -> EmailMessage:
    safe_name = html.escape(full_name.strip() or "there", quote=True)
    safe_title = html.escape(title.strip(), quote=True)
    safe_message = html.escape(message.strip(), quote=True)
    safe_category = html.escape(category.replace("_", " ").title(), quote=True)

    full_action_url: str | None = None
    if action_url and action_url.startswith("/") and not action_url.startswith("//"):
        full_action_url = f"{frontend_base_url.rstrip('/')}{action_url}"
    safe_action_url = html.escape(full_action_url, quote=True) if full_action_url else None

    msg = EmailMessage()
    msg["Subject"] = f"FoodLoop AI: {title.strip()}"
    msg["From"] = smtp_from
    msg["To"] = to_email

    action_text = f"\nView in FoodLoop AI: {full_action_url}\n" if full_action_url else ""
    text_body = (
        f"Hello {full_name.strip() or 'there'},\n\n"
        f"[{category.replace('_', ' ').title()}] {title.strip()}\n\n"
        f"{message.strip()}\n"
        f"{action_text}\n"
        "You received this email because you enabled FoodLoop AI email notifications in Settings.\n"
    )

    action_html = (
        f"<p style=\"margin: 20px 0;\">"
        f"<a href=\"{safe_action_url}\" style=\"display: inline-block; background-color: #1b4332; "
        "color: #ffffff; text-decoration: none; padding: 10px 18px; border-radius: 6px; font-weight: 600;\">"
        "Open in FoodLoop AI</a></p>"
        if safe_action_url
        else ""
    )
    html_body = (
        "<!DOCTYPE html>"
        "<html lang=\"en\">"
        "<body style=\"font-family: Arial, sans-serif; color: #1b2a22; background-color: #faf7f0; padding: 24px;\">"
        "<div style=\"max-width: 560px; margin: 0 auto; background: #ffffff; border: 1px solid #d9e2dc; "
        "border-radius: 8px; padding: 24px;\">"
        f"<p style=\"font-size: 12px; color: #2d6a4f; font-weight: 600; margin-top: 0;\">FoodLoop AI · {safe_category}</p>"
        f"<h2 style=\"color: #1b4332; margin-top: 4px;\">{safe_title}</h2>"
        f"<p>Hello {safe_name},</p>"
        f"<p>{safe_message}</p>"
        f"{action_html}"
        "<p style=\"font-size: 12px; color: #64748b; margin-bottom: 0;\">"
        "You can manage your notification preferences any time on the Settings page.</p>"
        "</div>"
        "</body>"
        "</html>"
    )

    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    return msg


async def send_notification_email(
    *,
    to_email: str,
    full_name: str,
    title: str,
    message: str,
    category: str,
    action_url: str | None = None,
) -> None:
    """Send an HTML + plain-text workflow notification email via configured SMTP."""
    settings = get_settings()
    msg = _build_notification_message(
        to_email=to_email,
        full_name=full_name,
        title=title,
        message=message,
        category=category,
        action_url=action_url,
        smtp_from=settings.smtp_from,
        frontend_base_url=settings.frontend_base_url,
    )
    try:
        await asyncio.to_thread(_send_smtp_sync, msg)
    except (smtplib.SMTPException, OSError, TimeoutError) as exc:
        logger.warning(
            "SMTP notification email delivery failed via %s:%s (%s)",
            settings.smtp_host,
            settings.smtp_port,
            type(exc).__name__,
        )
        raise EmailDeliveryError("Failed to deliver notification email") from exc
