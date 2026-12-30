"""On/off switches the superadmin can flip (platform_settings, key "feature_flags")."""

from __future__ import annotations

import logging
import time
from typing import Final

from db.stores.base import Store

logger = logging.getLogger(__name__)

SETTINGS_KEY = "feature_flags"
DEFAULTS: Final[dict[str, bool]] = {
    # Free restaurants (the 30-day trial) get the Pro ordering features.
    "free_gets_pro_ordering": True,
}
_CACHE_SECONDS = 30.0
_cache: tuple[float, dict[str, bool]] | None = None


def reset_cache() -> None:
    global _cache
    _cache = None


def clean_flags(raw: object) -> dict[str, bool]:
    stored = raw if isinstance(raw, dict) else {}
    return {k: stored[k] if isinstance(stored.get(k), bool) else v for k, v in DEFAULTS.items()}


class PlatformFlagsStore(Store):
    async def flags(self) -> dict[str, bool]:
        """Every flag (cached briefly). Any failure falls back to the defaults."""
        global _cache
        now = time.monotonic()
        if _cache and now - _cache[0] < _CACHE_SECONDS:
            return _cache[1]
        try:
            value = await self._run(self._read_sync)
        except Exception:  # noqa: BLE001 - table not migrated yet / DB hiccup: use defaults
            logger.warning("Could not read feature flags; using defaults", exc_info=True)
            return dict(DEFAULTS)
        _cache = (now, value)
        return value

    def _read_sync(self) -> dict[str, bool]:
        resp = (
            self._client.table("platform_settings").select("value").eq("key", SETTINGS_KEY).limit(1).execute()
        )
        rows = resp.data or []
        return clean_flags(rows[0].get("value") if rows else None)

    async def save(self, flags: dict[str, bool]) -> None:
        await self._run(self._write_sync, clean_flags(flags))
        reset_cache()

    def _write_sync(self, flags: dict[str, bool]) -> None:
        table = self._client.table("platform_settings")
        existing = table.select("key").eq("key", SETTINGS_KEY).limit(1).execute().data or []
        if existing:
            self._client.table("platform_settings").update({"value": flags}).eq("key", SETTINGS_KEY).execute()
        else:
            self._client.table("platform_settings").insert({"key": SETTINGS_KEY, "value": flags}).execute()
