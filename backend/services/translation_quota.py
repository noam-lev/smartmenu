"""Daily cap on automatic translation, shared by the dish editor, "translate what's missing" and the wizard."""

from __future__ import annotations

from typing import Any

from core.features import effective_limit
from core.locks import keyed_lock
from db.stores.plan_limits import PlanLimitsStore


class TranslationLimitError(Exception):
    def __init__(self, limit: int, used: int) -> None:
        super().__init__(f"Daily translation limit reached ({limit}).")
        self.limit = limit
        self.used = used


async def reserve_translation_units(
    limits: PlanLimitsStore, *, kind: str, units: int, plan_tier: str, user_id: str | None
) -> tuple[list[Any], int]:
    """Count `units` translated texts against the cap, or raise TranslationLimitError.

    Returns (event ids to refund if the AI call fails, the cap)."""
    cap = effective_limit(plan_tier, "max_translations", await limits.overrides())
    async with keyed_lock(kind):
        used = await limits.translation_units_used(kind)
        if used + units > cap:
            raise TranslationLimitError(cap, used)
        return await limits.record_translation_units(kind, units, user_id), cap


def restaurant_kind(restaurant_id: str) -> str:
    return f"translate:{restaurant_id}"


def account_kind(user_id: str) -> str:
    return f"translate:user:{user_id}"
