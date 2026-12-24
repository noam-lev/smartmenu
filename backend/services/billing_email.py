"""Email to the owner when a subscription payment fails (best effort, never breaks the webhook)."""

from __future__ import annotations

import asyncio
import logging

from supabase import Client

from core.config import get_settings
from db.stores.lifecycle import LifecycleStore
from services.email import build_email, resolve_locale
from services.lead_notification import _post_resend

logger = logging.getLogger(__name__)


async def notify_payment_failed(client: Client, restaurant_id: str) -> None:
    settings = get_settings()
    if not settings.resend_api_key:
        logger.warning("RESEND_API_KEY not set: payment-failed email not sent")
        return
    try:
        store = LifecycleStore(client)
        rows = await store.restaurant_summary(restaurant_id)
        emails = await store.owner_emails(restaurant_id)
        if not rows or not emails:
            return
        locale = resolve_locale(
            await store.owner_locale(restaurant_id), (rows.get("settings") or {}).get("default_locale")
        )
        site = settings.lead_site_url.rstrip("/")
        mail = build_email(
            "payment_failed", locale, name=rows["name"], site=site, cta_url=f"{site}/restaurants/{rows['slug']}/admin/billing"
        )
        await asyncio.to_thread(
            _post_resend,
            settings,
            {
                "from": settings.signup_from_email,
                "to": emails,
                "reply_to": (settings.lead_reply_to_email or "").strip() or None,
                "subject": mail.subject,
                "text": mail.text,
                "html": mail.html,
            },
        )
    except Exception:
        logger.exception("Payment-failed email failed for restaurant %s", restaurant_id)
