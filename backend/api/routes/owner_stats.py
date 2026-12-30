"""The owner's statistics screen. How much of it is returned depends on the plan."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from supabase import Client

from api.dependencies import (
    RestaurantAccessContext,
    get_accounts,
    get_supabase_client,
    verify_restaurant_access,
)
from api.routes.diner_events import get_menu_events
from core.features import DEFAULT_PLAN_TIER, plan_meets_feature
from core.ordering import plan_allows_ordering
from db.stores.accounts import AccountStore
from db.stores.menu_events import MenuEventStore
from db.stores.platform_flags import PlatformFlagsStore

router = APIRouter(tags=["owner"])

Level = Literal["basic", "full", "studio"]
_BASIC_DAYS = 30
_FULL_KEYS = ("visitors", "daily", "dishes", "languages", "hours", "sources", "tables")
_STUDIO_KEYS = ("orders", "revenue", "waiter_calls")


async def _level(access: RestaurantAccessContext, accounts: AccountStore, client: Client) -> Level:
    """Starter and ended trials see the total; Pro and running trials the menu; Studio orders too."""
    tier = str(access.get("plan_tier") or DEFAULT_PLAN_TIER)
    if access.get("role") == "superadmin" or plan_meets_feature(tier, "advanced_analytics"):
        return "studio"
    sub_status, stored_tier = await accounts.subscription_status(str(access["restaurant_id"]))
    flags = await PlatformFlagsStore(client).flags()
    # The same line as ordering: Pro, and free trials while the platform gives them Pro.
    full = plan_allows_ordering(stored_tier or "free", sub_status, free_gets_pro=flags["free_gets_pro_ordering"])
    return "full" if full else "basic"


@router.get("/{restaurant_slug}/stats")
async def get_stats(
    days: Literal["7", "30"] = Query(default="30"),
    locale: str = Query(default="he", max_length=8),
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    accounts: AccountStore = Depends(get_accounts),
    client: Client = Depends(get_supabase_client),
    store: MenuEventStore = Depends(get_menu_events),
) -> dict[str, Any]:
    level = await _level(access, accounts, client)
    span = _BASIC_DAYS if level == "basic" else int(days)
    raw = await store.stats(str(access["restaurant_id"]), span, locale)
    keys = ["views"]
    if level != "basic":
        keys += _FULL_KEYS
    if level == "studio":
        keys += _STUDIO_KEYS
    stats = {key: raw.get(key) for key in keys}
    if level == "full":  # order numbers per day belong to the order statistics
        stats["daily"] = [{"day": d["day"], "views": d["views"]} for d in raw.get("daily") or []]
    return {"level": level, "days": span, **stats}
