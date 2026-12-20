from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from html import escape
from typing import Any

from core.config import Settings
from services.email import build_email

logger = logging.getLogger(__name__)

_RESEND_API_URL = "https://api.resend.com/emails"
_USER_AGENT = "SmartMenu-Backend/1.0 (lead-notification)"


def _post_resend(settings: Settings, payload: dict[str, Any]) -> None:
    """Send one email via Resend. Raises RuntimeError on failure."""
    if not settings.resend_api_key:
        raise RuntimeError("Lead email is not configured.")

    payload = {key: value for key, value in payload.items() if value is not None}

    request = urllib.request.Request(
        _RESEND_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.resend_api_key}",
            "Content-Type": "application/json",
            "User-Agent": _USER_AGENT,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            if response.status >= 400:
                body = response.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"Resend returned {response.status}: {body}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        logger.exception("Resend HTTP error: %s", body)
        raise RuntimeError("Failed to send email via Resend.") from exc
    except urllib.error.URLError as exc:
        logger.exception("Resend network error")
        raise RuntimeError("Failed to send email via Resend.") from exc


def _format_lead_email(
    *,
    name: str,
    restaurant: str,
    email: str,
    phone: str,
    locale: str,
) -> tuple[str, str, str]:
    phone_line_he = f"טלפון: {phone}\n" if phone.strip() else ""
    phone_line_en = f"Phone: {phone}\n" if phone.strip() else ""

    if locale == "he":
        subject = f"פנייה חדשה מ-{name} ({restaurant})"
        text = (
            "פנייה חדשה מהדף הנחיתה של Tafrito\n\n"
            f"שם: {name}\n"
            f"מסעדה: {restaurant}\n"
            f"אימייל: {email}\n"
            f"{phone_line_he}"
            f"שפה: {locale}\n"
        )
    else:
        subject = f"New lead from {name} ({restaurant})"
        text = (
            "New landing-page lead for Tafrito\n\n"
            f"Name: {name}\n"
            f"Restaurant: {restaurant}\n"
            f"Email: {email}\n"
            f"{phone_line_en}"
            f"Locale: {locale}\n"
        )

    phone_html = f"<br/>Phone: {escape(phone)}" if phone.strip() else ""
    html = (
        "<p><strong>New landing-page lead for Tafrito</strong></p>"
        f"<p>Name: {escape(name)}<br/>Restaurant: {escape(restaurant)}<br/>"
        f"Email: {escape(email)}{phone_html}<br/>Locale: {escape(locale)}</p>"
    )
    return subject, text, html


def send_lead_notification(
    settings: Settings,
    *,
    name: str,
    restaurant: str,
    email: str,
    phone: str,
    locale: str,
) -> None:
    subject, text, html = _format_lead_email(
        name=name,
        restaurant=restaurant,
        email=email,
        phone=phone,
        locale=locale,
    )
    reply_to = (settings.lead_reply_to_email or "").strip() or email

    _post_resend(
        settings,
        {
            "from": settings.lead_from_email,
            "to": [settings.lead_notification_email],
            "subject": subject,
            "text": text,
            "html": html,
            "reply_to": reply_to,
        },
    )


def _guest_first_name(name: str) -> str:
    parts = name.strip().split()
    return parts[0] if parts else name.strip()


def send_welcome_email_safe(
    settings: Settings,
    *,
    to_email: str,
    name: str,
    locale: str,
) -> None:
    """
    Send welcome email to the lead. Failures are logged only — does not raise.
    """
    if not settings.resend_api_key:
        logger.warning("Welcome email skipped: RESEND_API_KEY is not configured.")
        return

    site_url = settings.lead_site_url.rstrip("/") or "https://tafrito.com"
    guest = _guest_first_name(name)

    try:
        mail = build_email("welcome_lead", locale, name=guest, site=site_url, cta_url=site_url)

        _post_resend(
            settings,
            {
                "from": settings.lead_from_email,
                "to": [to_email],
                "subject": mail.subject,
                "text": mail.text,
                "html": mail.html,
                "reply_to": (settings.lead_reply_to_email or "").strip() or None,
            },
        )
        logger.info("Welcome email sent to %s", to_email)
    except Exception:
        logger.exception("Welcome email failed for recipient=%s (lead flow continues)", to_email)
