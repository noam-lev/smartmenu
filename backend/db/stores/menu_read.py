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
from db.menu_cache import MenuCache, MenuVersion, menu_cache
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
                    slug,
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
    def __init__(
        self,
        client: Client,
        modifiers: ModifierStore,
        cache: MenuCache | None = None,
    ) -> None:
        super().__init__(client)
        self._modifiers = modifiers
        self._cache = cache if cache is not None else menu_cache

    async def get_fat_menu_by_slug(self, slug: str) -> MenuPayload | None:
        cache = self._cache
        if cache.needs_enablement_check():
            cache.set_enabled(await self._run(self._triggers_installed_sync))

        version: MenuVersion | None = None
        if cache.enabled:
            # Read the stamp before the menu: an edit landing in between leaves a
            # newer stamp in the DB, so the next request refetches.
            version = await self._run(self._fetch_menu_version_sync, slug)
            if version is not None:
                cached = cache.get(slug, version)
                if cached is not None:
                    return cached

        payload = await self._fetch_fat_menu(slug)
        if payload is not None and version is not None:
            cache.put(slug, version, payload)
        return payload

    async def _fetch_fat_menu(self, slug: str) -> MenuPayload | None:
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

    def _triggers_installed_sync(self) -> bool:
        try:
            response = self._client.rpc("menu_version_triggers_installed", {}).execute()
        except Exception:  # noqa: BLE001 - function missing until the migration runs
            return False
        return response.data is True

    def _fetch_menu_version_sync(self, slug: str) -> MenuVersion | None:
        response = (
            self._client.table("restaurants")
            .select("updated_at,menus(id,updated_at)")
            .eq("slug", slug.lower())
            .eq("is_active", True)
            .eq("menus.is_active", True)
            .limit(1)
            .execute()
        )
        restaurant = _first(response.data or [])
        if restaurant is None:
            return None
        menus = _as_list(restaurant.get("menus"))
        if not menus or not restaurant.get("updated_at"):
            return None
        # Every active menu counts: which one the menu query picks is not ordered.
        stamps = sorted(f"{m.get('id')}@{m.get('updated_at')}" for m in menus)
        return (str(restaurant["updated_at"]), *stamps)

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
