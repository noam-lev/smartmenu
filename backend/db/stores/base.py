"""Shared base for the per-aggregate data stores.

A Store owns a supabase client and the small tenancy lookups every aggregate needs
("which restaurant does this item/category belong to?"). Keeping them here means the
ownership rules live in exactly one place.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any, TypeVar

from postgrest.exceptions import APIError
from supabase import Client

from core.timing import record_db_call
from db.mappers import _as_dict, _first

T = TypeVar("T")


class Store:
    def __init__(self, client: Client) -> None:
        self._client = client

    @staticmethod
    async def _run(fn: Callable[..., T], *args: Any) -> T:
        """Run a blocking supabase-py call off the event loop (timed for Server-Timing)."""
        start = time.perf_counter()
        try:
            return await asyncio.to_thread(fn, *args)
        finally:
            record_db_call((time.perf_counter() - start) * 1000)

    # --- tenancy lookups -------------------------------------------------------------

    def _menu_item_restaurant_id(self, item_id: str) -> str | None:
        response = (
            self._client.table("menu_items")
            .select("restaurant_id")
            .eq("id", item_id)
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return None
        rid = row.get("restaurant_id")
        return str(rid) if rid else None

    def _restaurant_default_locale(self, restaurant_id: str) -> str:
        response = (
            self._client.table("restaurants")
            .select("settings")
            .eq("id", restaurant_id)
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return "en"
        settings = _as_dict(row.get("settings"))
        loc = settings.get("default_locale")
        if isinstance(loc, str) and loc.strip():
            return loc.strip().lower()
        return "en"

    def _get_active_menu_id_for_restaurant(self, restaurant_id: str) -> str | None:
        response = (
            self._client.table("menus")
            .select("id")
            .eq("restaurant_id", restaurant_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return None
        mid = row.get("id")
        return str(mid) if mid else None

    def _category_restaurant_id(self, category_id: str) -> str | None:
        cat_resp = (
            self._client.table("categories")
            .select("menu_id")
            .eq("id", category_id)
            .limit(1)
            .execute()
        )
        cat_row = _first(cat_resp.data or [])
        if not cat_row:
            return None
        menu_id = str(cat_row.get("menu_id") or "")
        if not menu_id:
            return None
        menu_resp = (
            self._client.table("menus")
            .select("restaurant_id")
            .eq("id", menu_id)
            .limit(1)
            .execute()
        )
        menu_row = _first(menu_resp.data or [])
        if not menu_row:
            return None
        rid = menu_row.get("restaurant_id")
        return str(rid) if rid else None

    def _bump_active_menus_updated_at_sync(self, restaurant_id: str) -> None:
        try:
            self._client.rpc(
                "bump_active_menus_updated_at",
                {"p_restaurant_id": restaurant_id},
            ).execute()
        except APIError:
            self._client.table("menus").update({"updated_at": "now()"}).eq(
                "restaurant_id",
                restaurant_id,
            ).eq("is_active", True).execute()
