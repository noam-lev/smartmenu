"""Public marketing endpoints (landing-page lead capture)."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from api.dependencies import get_supabase_client
from core.config import get_settings
from core.locales import FALLBACK_LOCALE, is_supported_locale
from services.turnstile import verify_turnstile
from services.lead_notification import send_lead_notification, send_welcome_email_safe

logger = logging.getLogger(__name__)

router = APIRouter(tags=["marketing"])

_LEAD_RATE_LIMIT_WINDOW_SECONDS = 60 * 60
_LEAD_RATE_LIMIT_MAX_REQUESTS = 8
_RATE_TABLE = "lead_rate_limits"


def _client_ip(request: Request) -> str:
    # Behind Railway's proxy uvicorn runs with --proxy-headers, so this is the real client IP.
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _enforce_lead_rate_limit(ip: str) -> None:
    """DB-backed limit shared by all instances. Fails open if the table is unavailable."""
    since = datetime.fromtimestamp(
        time.time() - _LEAD_RATE_LIMIT_WINDOW_SECONDS, tz=timezone.utc
    ).isoformat()
    try:
        response = (
            get_supabase_client()
            .table(_RATE_TABLE)
            .select("id", count="exact")
            .eq("ip", ip)
            .gte("created_at", since)
            .limit(1)
            .execute()
        )
        attempts = response.count or 0
    except Exception:
        logger.exception("Lead rate-limit check failed (is the %s migration applied?)", _RATE_TABLE)
        return

    if attempts >= _LEAD_RATE_LIMIT_MAX_REQUESTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many submissions. Please try again later.",
        )


def _record_lead_submission(ip: str) -> None:
    try:
        get_supabase_client().table(_RATE_TABLE).insert({"ip": ip}).execute()
    except Exception:
        logger.exception("Could not record lead submission for rate limiting")


class LeadSubmissionBody(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    restaurant: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: str = Field(default="", max_length=40)
    # Any supported language; an unknown code falls back to English instead of rejecting the lead.
    locale: str = "he"

    @field_validator("locale", mode="before")
    @classmethod
    def _known_locale(cls, value: object) -> str:
        return str(value).strip().lower() if is_supported_locale(value) else FALLBACK_LOCALE
    # Which landing-page entry point the form was opened from.
    source: Literal["general", "enterprise_plan", "custom_plan"] = "general"
    message: str = Field(default="", max_length=1500)
    # Cloudflare Turnstile token (verified only when TURNSTILE_SECRET_KEY is set).
    turnstile_token: str | None = None


@router.post("/leads", status_code=status.HTTP_201_CREATED)
async def submit_lead(request: Request, body: LeadSubmissionBody) -> dict[str, Any]:
    settings = get_settings()
    client_ip = _client_ip(request)
    _enforce_lead_rate_limit(client_ip)

    if not await verify_turnstile(body.turnstile_token, client_ip, action="lead"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification failed, please try again.",
        )

    if not settings.resend_api_key:
        logger.error("Lead submission blocked: RESEND_API_KEY is not configured.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Lead capture is temporarily unavailable.",
        )

    try:
        send_lead_notification(
            settings,
            name=body.name,
            restaurant=body.restaurant,
            email=str(body.email),
            phone=body.phone,
            locale=body.locale,
            source=body.source,
            message=body.message,
        )
    except RuntimeError as exc:
        logger.exception("Lead notification failed for IP %s", client_ip)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="We could not send your request right now. Please try again.",
        ) from exc

    send_welcome_email_safe(
        settings,
        to_email=str(body.email),
        name=body.name,
        locale=body.locale,
    )

    _record_lead_submission(client_ip)
    return {"ok": True}
