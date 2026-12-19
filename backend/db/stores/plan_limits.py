"""Plan-limit overrides (platform_settings) and the counts the limits are checked against."""

from __future__ import annotations

import logging
import time
from typing import Any

from core.features import clean_limit_overrides
from db.stores.base import Store

logger = logging.getLogger(__name__)

SETTINGS_KEY = "plan_limits"
_CACHE_SECONDS = 30.0
_cache: tuple[float, dict[str, dict[str, int]]] | None = None


def reset_cache() -> None:
    global _cache
    _cache = None


class PlanLimitsStore(Store):
    async def overrides(self) -> dict[str, dict[str, int]]:
        """Stored overrides (cached briefly). Any failure falls back to the code defaults."""
        global _cache
        now = time.monotonic()
        if _cache and now - _cache[0] < _CACHE_SECONDS:
            return _cache[1]
        try:
            value = await self._run(self._read_sync)
        except Exception:  # noqa: BLE001 - table not migrated yet / DB hiccup: use defaults
            logger.warning("Could not read plan limit overrides; using defaults", exc_info=True)
            return {}
        _cache = (now, value)
        return value

    def _read_sync(self) -> dict[str, dict[str, int]]:
        resp = (
            self._client.table("platform_settings").select("value").eq("key", SETTINGS_KEY).limit(1).execute()
        )
        rows = resp.data or []
        return clean_limit_overrides(rows[0].get("value") if rows else None)

    async def save_overrides(self, overrides: dict[str, dict[str, int]]) -> None:
        await self._run(self._write_sync, overrides)
        reset_cache()

    def _write_sync(self, overrides: dict[str, dict[str, int]]) -> None:
        table = self._client.table("platform_settings")
        existing = table.select("key").eq("key", SETTINGS_KEY).limit(1).execute().data or []
        if existing:
            self._client.table("platform_settings").update({"value": overrides}).eq("key", SETTINGS_KEY).execute()
        else:
            self._client.table("platform_settings").insert({"key": SETTINGS_KEY, "value": overrides}).execute()

    # -- counts ---------------------------------------------------------------------------

    async def count_items(self, restaurant_id: str) -> int:
        return await self._run(self._count_sync, "menu_items", "restaurant_id", [restaurant_id])

    async def count_categories(self, restaurant_id: str) -> int:
        menu_ids = await self._run(self._menu_ids_sync, restaurant_id)
        if not menu_ids:
            return 0
        return await self._run(self._count_sync, "categories", "menu_id", menu_ids)

    def _menu_ids_sync(self, restaurant_id: str) -> list[str]:
        resp = self._client.table("menus").select("id").eq("restaurant_id", restaurant_id).execute()
        return [str(r["id"]) for r in resp.data or []]

    def _count_sync(self, table: str, column: str, values: list[str]) -> int:
        q = self._client.table(table).select("id", count="exact")
        q = q.eq(column, values[0]) if len(values) == 1 else q.in_(column, values)
        resp = q.execute()
        count: Any = getattr(resp, "count", None)
        return int(count) if count is not None else len(resp.data or [])
