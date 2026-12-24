"""After one CAPTCHA, a diner's browser is trusted for a day instead of being asked every time.

The pass is signed with the CAPTCHA secret and bound to the restaurant and the device, so it
cannot be made up or moved. Spam limits and the owner's block list still apply to its holder."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from typing import Final

LIFETIME_SECONDS: Final[int] = 24 * 60 * 60


def _sign(restaurant_id: str, device_id: str, expires: int) -> str:
    key = os.getenv("TURNSTILE_SECRET_KEY", "").strip().encode()
    message = f"human-pass:{restaurant_id}:{device_id}:{expires}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def issue(restaurant_id: str, device_id: str) -> str:
    expires = int(time.time()) + LIFETIME_SECONDS
    return f"{expires}.{_sign(restaurant_id, device_id, expires)}"


def is_valid(token: str | None, restaurant_id: str, device_id: str) -> bool:
    if not token or not os.getenv("TURNSTILE_SECRET_KEY", "").strip():
        return False
    expires, _, signature = token.partition(".")
    if not expires.isdigit() or int(expires) < time.time():
        return False
    return hmac.compare_digest(signature.encode(), _sign(restaurant_id, device_id, int(expires)).encode())
