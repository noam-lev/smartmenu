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

    def send(to: list[str], subject: str, text: str) -> None:
        if not settings.resend_api_key:
            logger.warning("RESEND_API_KEY not set: lifecycle email not sent")
            return
        _post_resend(
            settings,
            {
                "from": settings.signup_from_email,
                "to": to,
                "reply_to": settings.lead_reply_to_email or None,
                "subject": subject,
                "text": text,
            },
        )

    async def send_async(to: list[str], subject: str, text: str) -> None:
        await asyncio.to_thread(send, to, subject, text)

    return await run_lifecycle(
        LifecycleStore(client), send_async, datetime.now(UTC), settings.lead_site_url.rstrip("/")
    )
