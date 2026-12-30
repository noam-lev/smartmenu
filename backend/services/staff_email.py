"""The email a waiter gets when the owner adds them (and on "send again")."""

from __future__ import annotations

import logging
import re
from urllib.parse import quote

from core.config import Settings
from services.email import build_email
from services.lead_notification import _post_resend

logger = logging.getLogger(__name__)


def app_origin(settings: Settings, origin: str | None) -> str:
    """The web app to link to. The caller's origin is used only if CORS already trusts it,
    so an owner cannot make us mail a link to some other site."""
    value = (origin or "").rstrip("/")
    trusted = value in settings.cors_origins or bool(
        value and settings.cors_origin_regex and re.fullmatch(settings.cors_origin_regex, value)
    )
    return value if trusted else settings.lead_site_url.rstrip("/")


def send_staff_invite(
    settings: Settings, *, email: str, restaurant_name: str, slug: str, locale: str, site: str
) -> bool:
    """True when the mail was handed to the provider; a failure never blocks adding the waiter."""
    if not settings.resend_api_key:
        logger.warning("RESEND_API_KEY not set: skipping the waiter email")
        return False
    mail = build_email(
        "staff_invite", locale, name=restaurant_name, site=site,
        cta_url=f"{site}/restaurants/{slug}/waiter?email={quote(email)}",
    )
    try:
        _post_resend(settings, {
            "from": settings.signup_from_email,
            "to": [email],
            "reply_to": settings.lead_reply_to_email or None,
            "subject": mail.subject,
            "text": mail.text,
            "html": mail.html,
        })
    except Exception:
        logger.exception("Waiter email failed for %s", slug)
        return False
    return True
