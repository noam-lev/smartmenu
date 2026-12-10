"""Upsell rules: "customers who order X are offered Y at a discount"."""

from __future__ import annotations

from typing import Any

from db.mappers import _as_dict, _first
from db.stores.base import Store


class UpsellStore(Store):
    async def patch_message(
        self,
        rule_id: str,
        restaurant_id: str,
        locale: str,
        message: str,
    ) -> bool:
        return await self._run(
            self._patch_message_sync, rule_id, restaurant_id, locale, message.strip()
        )

    async def create(
        self,
        trigger_item_id: str,
        restaurant_id: str,
        fields: dict[str, Any],
    ) -> str | None:
        return await self._run(self._create_sync, trigger_item_id, restaurant_id, fields)

    async def delete(self, rule_id: str, restaurant_id: str) -> bool:
        return await self._run(self._delete_sync, rule_id, restaurant_id)

    def _patch_message_sync(
        self,
        rule_id: str,
        restaurant_id: str,
        locale: str,
        message: str,
    ) -> bool:
        probe = (
            self._client.table("upsell_rules")
            .select("id,translations")
            .eq("id", rule_id)
            .eq("restaurant_id", restaurant_id)
            .limit(1)
            .execute()
        )
        row = _first(probe.data or [])
        if row is None:
            return False

        translations = _as_dict(row.get("translations"))
        bucket = _as_dict(translations.get(locale))
        bucket["custom_message"] = message
        translations[locale] = bucket

        default_locale = self._restaurant_default_locale(restaurant_id)
        patch: dict[str, Any] = {"translations": translations}
        if locale == default_locale:
            patch["custom_message"] = message

        response = (
            self._client.table("upsell_rules")
            .update(patch)
            .eq("id", rule_id)
            .eq("restaurant_id", restaurant_id)
            .execute()
        )
        return bool(response.data)

    def _create_sync(
        self,
        trigger_item_id: str,
        restaurant_id: str,
        fields: dict[str, Any],
    ) -> str | None:
        trigger_rid = self._menu_item_restaurant_id(trigger_item_id)
        if trigger_rid != restaurant_id:
            return None

        offer_id = str(fields.get("offer_item_id") or "")
        if not offer_id or offer_id == trigger_item_id:
            return None

        offer_rid = self._menu_item_restaurant_id(offer_id)
        if offer_rid != restaurant_id:
            return None

        discount_price = float(fields["discount_price"])
        cm = fields.get("custom_message")
        custom_message = cm.strip() if isinstance(cm, str) else ""

        row = {
            "restaurant_id": restaurant_id,
            "trigger_item_id": trigger_item_id,
            "offer_item_id": offer_id,
            "custom_message": custom_message,
            "discount_price": discount_price,
            "translations": {},
        }
        response = self._client.table("upsell_rules").insert(row).execute()
        inserted = _first(response.data or [])
        if inserted is None:
            return None
        new_id = inserted.get("id")
        return str(new_id) if new_id else None

    def _delete_sync(self, rule_id: str, restaurant_id: str) -> bool:
        probe = (
            self._client.table("upsell_rules")
            .select("id")
            .eq("id", rule_id)
            .eq("restaurant_id", restaurant_id)
            .limit(1)
            .execute()
        )
        if _first(probe.data or []) is None:
            return False

        self._client.table("upsell_rules").delete().eq("id", rule_id).eq(
            "restaurant_id",
            restaurant_id,
        ).execute()
        return True
