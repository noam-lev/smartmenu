"""Server-side product events (PostHog). A no-op unless POSTHOG_KEY is set (production only).

Events carry ids and numbers only: no names, emails or menu text. The SDK sends from a background
thread, and nothing here may ever break the request that reports the event.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from posthog import Posthog

from core.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def _client() -> Posthog | None:
    settings = get_settings()
    if not settings.posthog_key:
        return None
    return Posthog(settings.posthog_key, host=settings.posthog_host, disable_geoip=True)


# Refusals an upgrade would lift. Abuse caps (per IP, platform wide) are not listed.
PLAN_LIMIT_CODES = frozenset({
    "plan_limit", "forbidden_plan", "restaurant_limit", "menu_limit", "languages_limit",
    "staff_plan", "staff_limit", "printer_limit", "trial_parse_limit", "monthly_parse_limit",
    "daily_parse_limit", "translate_daily_limit",
})


def enabled() -> bool:
    return bool(get_settings().posthog_key)


def capture(user_id: str, event: str, properties: dict[str, Any] | None = None) -> None:
    try:
        client = _client()
        if client is None:
            return
        client.capture(
            event,
            distinct_id=str(user_id),
            properties={**(properties or {}), "environment": get_settings().environment, "source": "server"},
        )
    except Exception:
        logger.warning("Analytics event %s was not sent", event, exc_info=True)

