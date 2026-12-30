"""Emails to the owner about their subscription (best effort, never breaks the webhook)."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from supabase import Client

from core.config import get_settings
from db.stores.lifecycle import LifecycleStore
from services.email import build_email, resolve_locale
from services.lead_notification import _post_resend

logger = logging.getLogger(__name__)


async def notify_owner(
    client: Client,
    restaurant_id: str,
    kind: str,
    period_end: str | None = None,
    plan: str | None = None,
    amount: str | None = None,
) -> None:
    """Send template `kind` to the restaurant's owners; every button leads to the billing page."""
    settings = get_settings()
    if not settings.resend_api_key:
        logger.warning("RESEND_API_KEY not set: %s email not sent", kind)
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
            kind,
            locale,
            name=rows["name"],
            site=site,
            cta_url=f"{site}/restaurants/{rows['slug']}/admin/billing",
            date=datetime.fromisoformat(period_end.replace("Z", "+00:00")) if period_end else None,
            plan=plan,
            amount=amount,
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
        logger.exception("%s email failed for restaurant %s", kind, restaurant_id)
