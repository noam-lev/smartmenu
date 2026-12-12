"""Cloudflare Turnstile verification for costly unauthenticated-ish actions (menu parse)."""

from __future__ import annotations

import logging
import os

import httpx

logger = logging.getLogger(__name__)

_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def turnstile_enabled() -> bool:
    return bool(os.getenv("TURNSTILE_SECRET_KEY", "").strip())


async def verify_turnstile(token: str | None, ip: str | None) -> bool:
    """True when the token is valid. When TURNSTILE_SECRET_KEY is unset the check is
    skipped (dev, tests, and prod until the key is configured), with a warning."""
    secret = os.getenv("TURNSTILE_SECRET_KEY", "").strip()
    if not secret:
        logger.warning("TURNSTILE_SECRET_KEY not set: skipping CAPTCHA verification")
        return True
    if not token:
        return False
    data = {"secret": secret, "response": token}
    if ip:
        data["remoteip"] = ip
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.post(_VERIFY_URL, data=data)
        result = resp.json()
        if not result.get("success"):
            logger.warning(
                "Turnstile rejected token: error-codes=%s hostname=%s",
                result.get("error-codes"),
                result.get("hostname"),
            )
        return bool(result.get("success"))
    except Exception:
        logger.exception("Turnstile verification request failed")
        return False
