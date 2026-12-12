"""Categories (and the active menu's name): create, rename, recolor, reorder, delete."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from core.colors import normalize_hex_color
from core.menu_slug import DEFAULT_MENU_SLUG, slugify_menu_name, unique_slug
from db.mappers import _as_dict, _as_optional_dict, _first
from db.stores.base import Store


class CategoryStore(Store):
    async def create(self, restaurant_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        return await self._run(self._insert_category_sync, restaurant_id, fields)

    async def update(
        self,
        category_id: str,
        restaurant_id: str,
        locale: str | None = None,
        name: str | None = None,
        header_color: str | None = None,
        *,
        update_header_color: bool = False,
    ) -> dict[str, Any] | None:
        return await self._run(
            self._patch_category_sync,
            category_id,
            restaurant_id,
            locale,
            name.strip() if isinstance(name, str) else None,
            header_color,
            update_header_color,
        )

    async def update_active_menu_name(
        self,
        restaurant_id: str,
        names: dict[str, str],
    ) -> dict[str, Any] | None:
        return await self._run(self._update_active_menu_names_sync, restaurant_id, names)

    async def delete(self, category_id: str, restaurant_id: str) -> bool:
        return await self._run(self._delete_category_cascade_sync, category_id, restaurant_id)

    async def reorder(self, restaurant_id: str, category_ids: list[str]) -> bool:
        return await self._run(self._bulk_update_category_orders_sync, restaurant_id, category_ids)

    def _next_category_sort_order_for_menu(self, menu_id: str) -> int:
        response = (
            self._client.table("categories")
            .select("sort_order")
            .eq("menu_id", menu_id)
            .order("sort_order", desc=True)
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return 0
        return int(row.get("sort_order") or 0) + 1

    def _insert_category_sync(
        self,
        restaurant_id: str,
        fields: dict[str, Any],
    ) -> dict[str, Any] | None:
        menu_id = self._get_active_menu_id_for_restaurant(restaurant_id)
        if not menu_id:
            return None

        locale = str(fields.get("locale") or "en")
        name = str(fields.get("name") or "").strip()
        if not name:
            return None

        next_sort = self._next_category_sort_order_for_menu(menu_id)
        translations: dict[str, Any] = {locale: {"name": name}}

        row = {
            "menu_id": menu_id,
            "name": name,
            "sort_order": next_sort,
            "is_visible": True,
            "translations": translations,
            "header_color": normalize_hex_color(fields.get("header_color")),
        }
        response = self._client.table("categories").insert(row).execute()
        inserted = _first(response.data or [])
        if inserted is None:
            return None
        cid = str(inserted.get("id") or "")
        if not cid:
            return None
        self._bump_active_menus_updated_at_sync(restaurant_id)
        return self._category_owner_snapshot(inserted)

    def _patch_localized_name_sync(
        self,
        *,
        table: str,
        row_id: str,
        restaurant_id: str,
        locale: str,
        name: str,
        select: str,
        row_allowed: Callable[[dict[str, Any]], bool] | None = None,
        extra_update_eq: dict[str, Any] | None = None,
        shape: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> dict[str, Any] | None:
        probe = (
            self._client.table(table)
            .select(select)
            .eq("id", row_id)
            .limit(1)
            .execute()
        )
        row = _first(probe.data or [])
        if row is None:
            return None
        if row_allowed is not None and not row_allowed(row):
            return None

        translations = _as_dict(row.get("translations"))
        bucket = _as_dict(translations.get(locale))
        bucket["name"] = name
        translations[locale] = bucket

        default_locale = self._restaurant_default_locale(restaurant_id)
        patch: dict[str, Any] = {"translations": translations}
        if locale == default_locale:
            patch["name"] = name

        query = self._client.table(table).update(patch).eq("id", row_id)
        for column, value in (extra_update_eq or {}).items():
            query = query.eq(column, value)

        response = query.execute()
        if not response.data:
            return None
        updated = _first(response.data or [])
        if updated is None:
            return None
        return shape(updated)

    def _category_owner_snapshot(self, row: dict[str, Any]) -> dict[str, Any]:
        raw_color = row.get("header_color")
        header_color = normalize_hex_color(str(raw_color)) if raw_color else None
        return {
            "id": str(row.get("id") or ""),
            "name": str(row.get("name") or ""),
            "sort_order": int(row.get("sort_order") or 0),
            "header_color": header_color,
            "translations": _as_optional_dict(row.get("translations")),
        }

    def _patch_category_sync(
        self,
        category_id: str,
        restaurant_id: str,
        locale: str | None,
        name: str | None,
        header_color: str | None,
        update_header_color: bool,
    ) -> dict[str, Any] | None:
        if self._category_restaurant_id(category_id) != restaurant_id:
            return None

        probe = (
            self._client.table("categories")
            .select("id,name,translations,sort_order,header_color")
            .eq("id", category_id)
            .limit(1)
            .execute()
        )
        row = _first(probe.data or [])
        if row is None:
            return None

        patch: dict[str, Any] = {}

        if name is not None and locale is not None:
            translations = _as_dict(row.get("translations"))
            bucket = _as_dict(translations.get(locale))
            bucket["name"] = name
            translations[locale] = bucket
            patch["translations"] = translations

            default_locale = self._restaurant_default_locale(restaurant_id)
            if locale == default_locale:
                patch["name"] = name

        if update_header_color:
            patch["header_color"] = header_color

        if not patch:
            return self._category_owner_snapshot(row)

        response = (
            self._client.table("categories")
            .update(patch)
            .eq("id", category_id)
            .execute()
        )
        if not response.data:
            return None
        updated = _first(response.data or [])
        if updated is None:
            return None

        self._bump_active_menus_updated_at_sync(restaurant_id)
        return self._category_owner_snapshot(updated)

    def _update_active_menu_names_sync(
        self,
        restaurant_id: str,
        names: dict[str, str],
    ) -> dict[str, Any] | None:
        """Set the active menu's name in one or more locales; the URL slug follows the
        English name (or the base name when it is Latin), and stays put otherwise."""
        menu_id = self._get_active_menu_id_for_restaurant(restaurant_id)
        if not menu_id:
            return None
        select = "id,name,slug,translations,restaurant_id,updated_at"
        row = _first(
            self._client.table("menus").select(select).eq("id", menu_id).limit(1).execute().data
            or []
        )
        if row is None or str(row.get("restaurant_id") or "") != restaurant_id:
            return None

        translations = _as_dict(row.get("translations"))
        for locale, name in names.items():
            bucket = _as_dict(translations.get(locale))
            bucket["name"] = name.strip()
            translations[locale] = bucket

        patch: dict[str, Any] = {"translations": translations}
        default_locale = self._restaurant_default_locale(restaurant_id)
        if default_locale in names:
            patch["name"] = names[default_locale].strip()

        en_name = _as_dict(translations.get("en")).get("name")
        base = slugify_menu_name(str(en_name or "")) or slugify_menu_name(
            str(patch.get("name") or row.get("name") or "")
        )
        current_slug = str(row.get("slug") or DEFAULT_MENU_SLUG)
        if base and base != current_slug:
            others = (
                self._client.table("menus")
                .select("id,slug")
                .eq("restaurant_id", restaurant_id)
                .execute()
                .data
                or []
            )
            taken = {str(o.get("slug")) for o in others if str(o.get("id")) != menu_id}
            patch["slug"] = unique_slug(base, taken)

        response = (
            self._client.table("menus")
            .update(patch)
            .eq("id", menu_id)
            .eq("restaurant_id", restaurant_id)
            .execute()
        )
        updated = _first(response.data or [])
        if updated is None:
            return None
        return {
            "id": str(updated.get("id") or ""),
            "name": str(updated.get("name") or ""),
            "slug": str(updated.get("slug") or current_slug),
            "last_updated": str(updated.get("updated_at") or ""),
            "translations": _as_optional_dict(updated.get("translations")),
        }

    def _delete_category_cascade_sync(self, category_id: str, restaurant_id: str) -> bool:
        if self._category_restaurant_id(category_id) != restaurant_id:
            return False

        probe = (
            self._client.table("categories")
            .select("id")
            .eq("id", category_id)
            .limit(1)
            .execute()
        )
        if _first(probe.data or []) is None:
            return False

        items_resp = (
            self._client.table("menu_items")
            .select("id")
            .eq("category_id", category_id)
            .execute()
        )
        item_ids = [str(r.get("id")) for r in (items_resp.data or []) if r.get("id")]

        if item_ids:
            self._client.table("item_variants").delete().in_("menu_item_id", item_ids).execute()
            self._client.table("upsell_rules").delete().in_("trigger_item_id", item_ids).execute()
            self._client.table("upsell_rules").delete().in_("offer_item_id", item_ids).execute()
            self._client.table("menu_items").delete().in_("id", item_ids).execute()

        self._client.table("categories").delete().eq("id", category_id).execute()
        return True

    def _bulk_update_category_orders_sync(
        self,
        restaurant_id: str,
        category_ids: list[str],
    ) -> bool:
        clean_ids: list[str] = []
        for category_id in category_ids:
            normalized = str(category_id or "").strip()
            if not normalized:
                return False
            clean_ids.append(normalized)

        if not clean_ids:
            return True
        if len(clean_ids) != len(set(clean_ids)):
            return False

        menu_id = self._get_active_menu_id_for_restaurant(restaurant_id)
        if not menu_id:
            return False

        probe = (
            self._client.table("categories")
            .select("id")
            .eq("menu_id", menu_id)
            .in_("id", clean_ids)
            .execute()
        )
        found_ids = {str(row.get("id") or "") for row in (probe.data or [])}
        if len(found_ids) != len(clean_ids):
            return False

        for index, category_id in enumerate(clean_ids):
            self._client.table("categories").update({"sort_order": index}).eq(
                "id",
                category_id,
            ).eq("menu_id", menu_id).execute()
        return True
