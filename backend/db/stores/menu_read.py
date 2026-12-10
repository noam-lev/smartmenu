"""Public menu read (the diner-facing "fat menu") and slug lookups."""

from __future__ import annotations

from typing import Any

from supabase import Client

from core.menu_lookup import (
    MENU_NOT_PUBLISHABLE,
    NO_ACTIVE_MENU,
    RESTAURANT_INACTIVE,
    RESTAURANT_NOT_FOUND,
)
from db.mappers import (
    _as_list,
    _build_menu_payload,
    _collect_menu_item_ids_from_restaurant,
    _first,
    _inject_modifier_groups_into_restaurant,
)
from db.stores.base import Store
from db.stores.modifiers import ModifierStore
from models.schemas import MenuPayload

_MENU_SELECT = """
                id,
                name,
                slug,
                settings,
                is_active,
                menus(
                    id,
                    name,
                    translations,
                    is_active,
                    updated_at,
                    categories(
                        id,
                        name,
                        header_color,
                        translations,
                        sort_order,
                        is_visible,
                        menu_items(
                            id,
                            name,
                            description,
                            base_price,
                            is_available,
                            is_visible,
                            sort_order,
                            image_url,
                            metadata,
                            translations,
                            item_variants(
                                id,
                                name,
                                price
                            ),
                            upsell_rules!upsell_rules_trigger_item_id_fkey(
                                *,
                                translations,
                                offer_item:menu_items!upsell_rules_offer_item_id_fkey(*)
                            )
                        )
                    )
                )
                """


class MenuReadStore(Store):
    def __init__(self, client: Client, modifiers: ModifierStore) -> None:
        super().__init__(client)
        self._modifiers = modifiers

    async def get_fat_menu_by_slug(self, slug: str) -> MenuPayload | None:
        response_data = await self._run(self._fetch_restaurant_menu, slug)
        restaurant = _first(response_data)

        if restaurant is None:
            return None

        item_ids = _collect_menu_item_ids_from_restaurant(restaurant)
        if item_ids:
            by_item_id = await self._run(self._modifiers.fetch_assignments_by_item_ids, item_ids)
            if by_item_id:
                _inject_modifier_groups_into_restaurant(restaurant, by_item_id)

        active_menu = _first(_as_list(restaurant.get("menus")))
        if active_menu is None:
            return None

        return _build_menu_payload(restaurant=restaurant, menu=active_menu)

    async def diagnose_not_found_reason(self, slug: str) -> str:
        return await self._run(self._diagnose_menu_not_found_reason_sync, slug)

    async def restaurant_id_by_slug(self, slug: str) -> str | None:
        return await self._run(self._fetch_restaurant_id_by_slug, slug)

    def _diagnose_menu_not_found_reason_sync(self, slug: str) -> str:
        normalized = slug.lower()
        response = (
            self._client.table("restaurants")
            .select("id,is_active")
            .eq("slug", normalized)
            .limit(1)
            .execute()
        )
        restaurant = _first(response.data or [])
        if restaurant is None:
            return RESTAURANT_NOT_FOUND

        if not bool(restaurant.get("is_active")):
            return RESTAURANT_INACTIVE

        restaurant_id = str(restaurant.get("id") or "")
        if not restaurant_id:
            return RESTAURANT_NOT_FOUND

        menu_response = (
            self._client.table("menus")
            .select("id")
            .eq("restaurant_id", restaurant_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        if _first(menu_response.data or []) is None:
            return NO_ACTIVE_MENU

        return MENU_NOT_PUBLISHABLE

    def _fetch_restaurant_id_by_slug(self, slug: str) -> str | None:
        response = (
            self._client.table("restaurants")
            .select("id")
            .eq("slug", slug.lower())
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return None
        rid = row.get("id")
        return str(rid) if rid else None

    def _execute_restaurant_menu_query(
        self,
        slug: str,
        select_graph: str,
    ) -> list[dict[str, Any]]:
        response = (
            self._client.table("restaurants")
            .select(select_graph)
            .eq("slug", slug.lower())
            .eq("is_active", True)
            .eq("menus.is_active", True)
            .eq("menus.categories.is_visible", True)
            .eq("menus.categories.menu_items.is_visible", True)
            .limit(1)
            .execute()
        )
        return response.data or []

    def _fetch_restaurant_menu(self, slug: str) -> list[dict[str, Any]]:
        return self._execute_restaurant_menu_query(slug, _MENU_SELECT)
