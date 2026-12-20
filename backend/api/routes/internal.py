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
from db.stores.lifecycle import LifecycleStore
from services.email import Email
from services.lead_notification import _post_resend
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

    if not settings.lifecycle_enabled:
        # Dormant until subscription billing exists (see services/trial_lifecycle.py).
        raise HTTPException(status_code=404, detail="Not found.")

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

    return await run_lifecycle(
        LifecycleStore(client),
        send_async,
        datetime.now(UTC),
        settings.lead_site_url.rstrip("/"),
        reply_to,
        purge_enabled=settings.lifecycle_purge_enabled,
    )
