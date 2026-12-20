"""Cloudflare Turnstile verification for public, unauthenticated forms (lead capture)."""

from __future__ import annotations

import logging
import os

import httpx

logger = logging.getLogger(__name__)

_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def turnstile_enabled() -> bool:
    return bool(os.getenv("TURNSTILE_SECRET_KEY", "").strip())


async def verify_turnstile(token: str | None, ip: str | None, action: str | None = None) -> bool:
    """True when the token is valid (single use, matching action and allowed hostname).

    When TURNSTILE_SECRET_KEY is unset the check is skipped (dev, tests, and prod until the
    key is configured), with a warning. TURNSTILE_HOSTNAMES (comma-separated) optionally
    restricts which frontend hostnames a token may come from."""
    secret = os.getenv("TURNSTILE_SECRET_KEY", "").strip()
    if not secret:
        logger.warning("TURNSTILE_SECRET_KEY not set: skipping CAPTCHA verification")
        return True
    if not token:
        return False
    data = {"secret": secret, "response": token}
    if ip and ip != "unknown":
        data["remoteip"] = ip
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(_VERIFY_URL, data=data)
        body = resp.json()
    except Exception:
        logger.exception("Turnstile verification request failed")
        return False
    if not body.get("success"):
        logger.info("Turnstile rejected token: %s", body.get("error-codes"))
        return False
    if action and body.get("action") != action:
        logger.warning("Turnstile action mismatch: expected %s, got %s", action, body.get("action"))
        return False
    allowed = {h.strip().lower() for h in os.getenv("TURNSTILE_HOSTNAMES", "").split(",") if h.strip()}
    if allowed and str(body.get("hostname", "")).lower() not in allowed:
        logger.warning("Turnstile hostname not allowed: %s", body.get("hostname"))
        return False
    return True
