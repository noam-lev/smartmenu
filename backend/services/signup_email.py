"""Emails around owner self-signup: a welcome to the owner and a heads-up to the team.

Best effort: a failure is logged and never affects the signup itself.
"""

from __future__ import annotations

import logging
from typing import Any

from core.config import Settings, get_settings
from services.email import build_email
from services.lead_notification import _post_resend

logger = logging.getLogger(__name__)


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
        mail = build_email(
            "welcome_owner",
            locale,
            name=restaurant_name,
            site=site,
            cta_url=f"{site}/restaurants/{slug}/admin",
            link_url=f"{site}/restaurants/{slug}/menus/main-menu",
        )
        try:
            _post_resend(
                settings,
                {
                    "from": settings.signup_from_email,
                    "to": [owner_email],
                    "reply_to": settings.lead_reply_to_email or None,
                    "subject": mail.subject,
                    "text": mail.text,
                    "html": mail.html,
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
