"""Ordering settings and capabilities (pure functions, no I/O).

`restaurants.settings.ordering` holds what the owner switched on; the plan decides what is allowed.
Everything is off until the owner turns it on: a restaurant with nobody watching the orders screen
must never receive orders.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

from core.features import plan_meets_feature, tier_level

DINER_CHANNELS: Final[tuple[str, ...]] = ("table", "named")
CHANNEL_KEYS: Final[tuple[str, ...]] = (*DINER_CHANNELS, "waiter")
MAX_TABLES: Final[int] = 500
# Which waiting order of one table is turned away; the owner may change it.
DEFAULT_REJECT_FROM: Final[int] = 4
MIN_REJECT_FROM: Final[int] = 2
MAX_REJECT_FROM: Final[int] = 20

# Subscription statuses whose plan_tier counts (anything else falls back to free).
_TIER_STATUSES: Final[frozenset[str]] = frozenset({"active", "trialing", "grace", "expired"})
# A free-tier restaurant whose trial ended takes no new orders.
_TRIAL_OVER: Final[frozenset[str]] = frozenset({"grace", "expired"})


@dataclass(frozen=True)
class OrderingSettings:
    table: bool = False
    named: bool = False
    waiter: bool = False
    waiter_call: bool = False
    auto_accept: bool = False
    table_count: int | None = None
    table_reject_from: int = DEFAULT_REJECT_FROM
    tables: bool = False  # the restaurant works with tables

    def diner_channels(self) -> list[str]:
        return [c for c in DINER_CHANNELS if getattr(self, c)]


def parse_ordering_settings(settings: object) -> OrderingSettings:
    """Read `settings["ordering"]`; anything missing or malformed counts as off."""
    raw = settings.get("ordering") if isinstance(settings, dict) else None
    if not isinstance(raw, dict):
        return OrderingSettings()
    channels = raw.get("channels") if isinstance(raw.get("channels"), dict) else {}
    count = raw.get("table_count")
    valid_count = isinstance(count, int) and not isinstance(count, bool) and 1 <= count <= MAX_TABLES
    tables = raw.get("tables") if isinstance(raw.get("tables"), bool) else channels.get("table") is True
    reject = raw.get("table_reject_from")
    valid_reject = (
        isinstance(reject, int) and not isinstance(reject, bool)
        and MIN_REJECT_FROM <= reject <= MAX_REJECT_FROM
    )
    return OrderingSettings(
        tables=tables,
        table=tables and channels.get("table") is True,
        named=channels.get("named") is True,
        waiter=channels.get("waiter") is True,
        # Calling a waiter only makes sense from a table.
        waiter_call=raw.get("waiter_call") is True and tables,
        auto_accept=raw.get("auto_accept") is True,
        table_count=count if valid_count else None,
        table_reject_from=reject if valid_reject else DEFAULT_REJECT_FROM,
    )


def effective_tier(plan_tier: str, status: str) -> str:
    return plan_tier if status in _TIER_STATUSES else "free"


def plan_allows_ordering(plan_tier: str, status: str, *, free_gets_pro: bool) -> bool:
    """Whether the plan lets this restaurant take orders at all (Pro and up)."""
    tier = effective_tier(plan_tier, status)
    if tier_level(tier) == 0:
        return free_gets_pro and status not in _TRIAL_OVER
    return plan_meets_feature(tier, "ordering")


@dataclass(frozen=True)
class Capabilities:
    """What this restaurant can do right now (plan AND the owner's switches)."""

    allowed: bool  # the plan permits ordering
    diner_channels: tuple[str, ...]  # channels diners may use
    waiter: bool  # staff may enter orders
    waiter_call: bool
    table_count: int | None
    tables: bool = False


def ordering_capabilities(
    plan_tier: str, status: str, settings: object, *, free_gets_pro: bool
) -> Capabilities:
    allowed = plan_allows_ordering(plan_tier, status, free_gets_pro=free_gets_pro)
    prefs = parse_ordering_settings(settings)
    return Capabilities(
        allowed=allowed,
        diner_channels=tuple(prefs.diner_channels()) if allowed else (),
        waiter=allowed and prefs.waiter,
        waiter_call=allowed and prefs.waiter_call,
        table_count=prefs.table_count,
        tables=prefs.tables,
    )
