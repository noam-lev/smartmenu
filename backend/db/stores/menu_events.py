"""Raw diner events on menu pages (see migration menu_analytics)."""

from __future__ import annotations

from typing import Any

from db.stores.base import Store


class MenuEventStore(Store):
    async def restaurant_id(self, slug: str) -> str | None:
        return await self._run(self._restaurant_id_sync, slug)

    def _restaurant_id_sync(self, slug: str) -> str | None:
        rows = (
            self._client.table("restaurants").select("id")
            .eq("slug", slug.lower()).eq("is_active", True).limit(1).execute().data
        )
        return str(rows[0]["id"]) if rows else None

    async def own_items(self, restaurant_id: str, item_ids: list[str]) -> set[str]:
        """Which of these dishes belong to the restaurant (others would break the insert)."""
        return await self._run(self._own_items_sync, restaurant_id, item_ids)

    def _own_items_sync(self, restaurant_id: str, item_ids: list[str]) -> set[str]:
        rows = (
            self._client.table("menu_items").select("id")
            .eq("restaurant_id", restaurant_id).in_("id", item_ids).execute().data
        )
        return {str(row["id"]) for row in rows or []}

    async def insert(self, rows: list[dict[str, Any]]) -> None:
        await self._run(lambda: self._client.table("events").insert(rows).execute())

    async def stats(self, restaurant_id: str, days: int, locale: str) -> dict[str, Any]:
        args = {"p_restaurant_id": restaurant_id, "p_days": days, "p_locale": locale}
        return await self._run(lambda: self._client.rpc("menu_stats", args).execute().data or {})
