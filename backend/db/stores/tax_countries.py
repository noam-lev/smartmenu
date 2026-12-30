"""Default tax per country (platform_settings, key "tax_countries").

These only pre-fill the owner's tax form; the owner confirms or edits them.
The rates are the ones for a sit-down restaurant meal, which in most of Europe is lower
than the standard VAT rate.
"""

from __future__ import annotations

import logging
from typing import Any, Final

from db.stores.base import Store

logger = logging.getLogger(__name__)

SETTINGS_KEY = "tax_countries"


def _row(code: str, rate: float | None, label: str, mode: str = "inclusive") -> dict[str, Any]:
    return {"code": code, "rate": rate, "label": label, "mode": mode}


DEFAULTS: Final[list[dict[str, Any]]] = [
    _row("IL", 18, "מע״מ"),
    _row("GB", 20, "VAT"),
    _row("IE", 9, "VAT"),
    _row("DE", 7, "MwSt."),
    _row("NL", 9, "btw"),
    _row("FR", 10, "TVA"),
    _row("ES", 10, "IVA"),
    _row("IT", 10, "IVA"),
    _row("PL", 8, "VAT"),
    # Sales tax differs by state and city: the owner types it.
    _row("US", None, "Sales tax", "exclusive"),
]


class TaxCountriesStore(Store):
    async def all(self) -> list[dict[str, Any]]:
        def call() -> list[dict[str, Any]]:
            try:
                rows = (
                    self._client.table("platform_settings")
                    .select("value").eq("key", SETTINGS_KEY).limit(1).execute().data
                )
            except Exception:  # noqa: BLE001 - table missing: the built-in list still works
                logger.warning("could not read tax countries", exc_info=True)
                rows = []
            stored = rows[0].get("value") if rows else None
            return stored if isinstance(stored, list) and stored else DEFAULTS

        return await self._run(call)

    async def save(self, countries: list[dict[str, Any]]) -> None:
        def call() -> None:
            table = self._client.table("platform_settings")
            if table.select("key").eq("key", SETTINGS_KEY).limit(1).execute().data:
                self._client.table("platform_settings").update({"value": countries}).eq("key", SETTINGS_KEY).execute()
            else:
                self._client.table("platform_settings").insert({"key": SETTINGS_KEY, "value": countries}).execute()

        await self._run(call)
