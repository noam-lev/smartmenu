"""Emails around owner self-signup: a welcome to the owner and a heads-up to the team.

Best effort: a failure is logged and never affects the signup itself.
"""

from __future__ import annotations

import logging
from html import escape
from typing import Any

from core.config import Settings, get_settings
from services.lead_notification import _post_resend

logger = logging.getLogger(__name__)


def _welcome(name: str, slug: str, locale: str, site: str) -> tuple[str, str, str]:
    menu = f"{site}/restaurants/{slug}/menus/main-menu"
    admin = f"{site}/{slug}/admin"
    if locale == "he":
        subject = f"התפריט של {name} באוויר"
        text = (
            f"ברוכים הבאים ל־Tafrito!\n\nהתפריט של {name} מפורסם:\n{menu}\n\n"
            f"לעריכה ולניהול: {admin}\n\n"
            "יש לכם 30 ימי ניסיון חינם. נזכיר לכם לפני שהם מסתיימים.\n"
            "לשאלות אפשר פשוט להשיב למייל הזה."
        )
        direction = "rtl"
    else:
        subject = f"{name}'s menu is live"
        text = (
            f"Welcome to Tafrito!\n\nThe menu for {name} is published:\n{menu}\n\n"
            f"Edit and manage it here: {admin}\n\n"
            "You have a free 30-day trial. We'll remind you before it ends.\n"
            "Questions? Just reply to this email."
        )
        direction = "ltr"
    html = f'<div dir="{direction}" style="font-family:sans-serif;white-space:pre-line">{escape(text)}</div>'
    return subject, text, html


def send_signup_emails(
    settings: Settings,
    *,
    owner_email: str | None,
    restaurant_name: str,
    slug: str,
    locale: str,
) -> None:
    if not settings.resend_api_key:
        logger.warning("RESEND_API_KEY not set: skipping signup emails")
        return
    site = settings.lead_site_url.rstrip("/")
    if owner_email:
        subject, text, html = _welcome(restaurant_name, slug, locale, site)
        try:
            _post_resend(
                settings,
                {
                    "from": settings.signup_from_email,
                    "to": [owner_email],
                    "reply_to": settings.lead_reply_to_email or None,
                    "subject": subject,
                    "text": text,
                    "html": html,
                },
            )
        except Exception:
            logger.exception("Welcome email failed for %s", slug)
    try:
        _post_resend(
            settings,
            {
                "from": settings.signup_from_email,
                "to": [settings.lead_notification_email],
                "subject": f"New self-signup: {restaurant_name} ({slug})",
                "text": f"Restaurant: {restaurant_name}\nSlug: {slug}\nOwner: {owner_email or 'unknown'}\n"
                f"Menu: {site}/restaurants/{slug}/menus/main-menu\n",
            },
        )
    except Exception:
        logger.exception("Team signup notification failed for %s", slug)


def notify_signup(client: Any, user_id: str, restaurant_name: str, slug: str, locale: str) -> None:
    """Look up the owner's email and send both emails. Safe to run in a thread."""
    email: str | None = None
    try:
        email = client.auth.admin.get_user_by_id(user_id).user.email
    except Exception:
        logger.exception("Could not read owner email for %s", user_id)
    send_signup_emails(
        get_settings(), owner_email=email, restaurant_name=restaurant_name, slug=slug, locale=locale
    )
