"""Operational endpoints called by a scheduler, not by browsers. Disabled without CRON_SECRET."""

from __future__ import annotations

import asyncio
import hmac
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from supabase import Client

from api.dependencies import get_supabase_client
from core.config import get_settings
from db.stores.billing import BillingStore
from db.stores.lifecycle import LifecycleStore
from services.billing_email import notify_owner
from services.card_trial_reminder import run_card_reminders
from services.email import Email
from services.lead_notification import _post_resend
from services.polar_client import PolarClient
from services.trial_lifecycle import run_lifecycle

logger = logging.getLogger(__name__)
router = APIRouter(tags=["internal"])


def _check_secret(provided: str | None) -> None:
    secret = get_settings().cron_secret
    if not secret:
        raise HTTPException(status_code=404, detail="Not found.")
    if not provided or not hmac.compare_digest(provided, secret):
        raise HTTPException(status_code=403, detail="Forbidden.")


@router.post("/lifecycle/run")
async def run_trial_lifecycle(
    x_cron_secret: str | None = Header(default=None),
    client: Client = Depends(get_supabase_client),
) -> dict[str, int]:
    _check_secret(x_cron_secret)
    settings = get_settings()

    billing_on = bool(settings.polar_access_token and settings.polar_product_ids)
    counts: dict[str, int] = {}
    if billing_on:

        async def remind(restaurant_id: str, date: str, plan: str, amount: str) -> None:
            await notify_owner(client, restaurant_id, "card_reminder", date, plan=plan, amount=amount)

        counts = await run_card_reminders(
            BillingStore(client), PolarClient(settings), settings, remind, datetime.now(UTC)
        )

    if not settings.lifecycle_enabled:
        # Trial expiry is switched on separately (see services/trial_lifecycle.py).
        if not billing_on:
            raise HTTPException(status_code=404, detail="Not found.")
        return counts

    reply_to = (settings.lead_reply_to_email or "").strip() or None

    def send(to: list[str], mail: Email) -> None:
        if not settings.resend_api_key:
            logger.warning("RESEND_API_KEY not set: lifecycle email not sent")
            return
        _post_resend(
            settings,
            {
                "from": settings.signup_from_email,
                "to": to,
                "reply_to": reply_to,
                "subject": mail.subject,
                "text": mail.text,
                "html": mail.html,
            },
        )

    async def send_async(to: list[str], mail: Email) -> None:
        await asyncio.to_thread(send, to, mail)

    return counts | await run_lifecycle(
        LifecycleStore(client),
        send_async,
        datetime.now(UTC),
        settings.lead_site_url.rstrip("/"),
        reply_to,
        purge_enabled=settings.lifecycle_purge_enabled,
    )
