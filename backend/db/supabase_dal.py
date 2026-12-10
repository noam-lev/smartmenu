import asyncio
import logging
from typing import Any

from supabase import Client

logger = logging.getLogger(__name__)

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

from core.menu_lookup import (
    MENU_NOT_PUBLISHABLE,
    NO_ACTIVE_MENU,
    RESTAURANT_INACTIVE,
    RESTAURANT_NOT_FOUND,
)
from db.repository import MenuRepository
from db.mappers import (
    _as_list,
    _build_menu_payload,
    _collect_menu_item_ids_from_restaurant,
    _first,
    _inject_modifier_groups_into_restaurant,
)
from db.stores.base import Store
from db.stores.categories import CategoryStore
from db.stores.items import ItemStore
from db.stores.modifiers import ModifierStore
from db.stores.restaurants import RestaurantStore
from db.stores.upsells import UpsellStore
from models.schemas import MenuPayload


class SupabaseDAL(Store, MenuRepository):
    def __init__(self, client: Client) -> None:
        super().__init__(client)
        self._upsells = UpsellStore(client)
        self._modifiers = ModifierStore(client)
        self._categories = CategoryStore(client)
        self._items = ItemStore(client)
        self._restaurants = RestaurantStore(client)

    async def get_fat_menu_by_slug(self, slug: str) -> MenuPayload | None:
        response_data = await asyncio.to_thread(self._fetch_restaurant_menu, slug)
        restaurant = _first(response_data)

        if restaurant is None:
            return None

        item_ids = _collect_menu_item_ids_from_restaurant(restaurant)
        if item_ids:
            by_item_id = await asyncio.to_thread(
                self._modifiers.fetch_assignments_by_item_ids,
                item_ids,
            )
            if by_item_id:
                _inject_modifier_groups_into_restaurant(restaurant, by_item_id)

        active_menu = _first(_as_list(restaurant.get("menus")))
        if active_menu is None:
            return None

        return _build_menu_payload(restaurant=restaurant, menu=active_menu)

    async def diagnose_menu_not_found_reason(self, slug: str) -> str:
        return await asyncio.to_thread(self._diagnose_menu_not_found_reason_sync, slug)

    async def get_restaurant_id_by_slug(self, slug: str) -> str | None:
        return await asyncio.to_thread(self._fetch_restaurant_id_by_slug, slug)

    async def patch_upsell_rule_message(
        self,
        rule_id: str,
        restaurant_id: str,
        locale: str,
        message: str,
    ) -> bool:
        return await self._upsells.patch_message(rule_id, restaurant_id, locale, message)

    async def create_upsell_rule(
        self,
        trigger_item_id: str,
        restaurant_id: str,
        fields: dict[str, Any],
    ) -> str | None:
        return await self._upsells.create(trigger_item_id, restaurant_id, fields)

    async def delete_upsell_rule(self, rule_id: str, restaurant_id: str) -> bool:
        return await self._upsells.delete(rule_id, restaurant_id)

    async def list_modifier_groups(self, restaurant_id: str) -> list[dict[str, Any]]:
        return await self._modifiers.list_groups(restaurant_id)

    async def create_modifier_group_atomic(
        self,
        restaurant_id: str,
        attach_to_item_id: str,
        fields: dict[str, Any],
    ) -> str | None:
        return await self._modifiers.create_group_atomic(restaurant_id, attach_to_item_id, fields)

    async def attach_modifier_group(
        self,
        menu_item_id: str,
        modifier_group_id: str,
        restaurant_id: str,
    ) -> bool:
        return await self._modifiers.attach(menu_item_id, modifier_group_id, restaurant_id)

    async def detach_modifier_group(
        self,
        menu_item_id: str,
        modifier_group_id: str,
        restaurant_id: str,
    ) -> bool:
        return await self._modifiers.detach(menu_item_id, modifier_group_id, restaurant_id)

    async def update_modifier_group(
        self,
        group_id: str,
        restaurant_id: str,
        fields: dict[str, Any],
    ) -> bool:
        return await self._modifiers.update_group(group_id, restaurant_id, fields)

    async def delete_modifier_group(self, group_id: str, restaurant_id: str) -> str | None:
        return await self._modifiers.delete_group(group_id, restaurant_id)

    async def create_category(
        self,
        restaurant_id: str,
        fields: dict[str, Any],
    ) -> dict[str, Any] | None:
        return await self._categories.create(restaurant_id, fields)

    async def update_category(
        self,
        category_id: str,
        restaurant_id: str,
        locale: str | None = None,
        name: str | None = None,
        header_color: str | None = None,
        *,
        update_header_color: bool = False,
    ) -> dict[str, Any] | None:
        return await self._categories.update(
            category_id,
            restaurant_id,
            locale,
            name,
            header_color,
            update_header_color=update_header_color,
        )

    async def update_active_menu_name(
        self,
        restaurant_id: str,
        locale: str,
        name: str,
    ) -> dict[str, Any] | None:
        return await self._categories.update_active_menu_name(restaurant_id, locale, name)

    async def delete_category(self, category_id: str, restaurant_id: str) -> bool:
        return await self._categories.delete(category_id, restaurant_id)

    async def update_categories_order(
        self,
        restaurant_id: str,
        category_ids: list[str],
    ) -> bool:
        return await self._categories.reorder(restaurant_id, category_ids)

    async def update_item_availability(
        self,
        item_id: str,
        is_available: bool,
        restaurant_id: str,
    ) -> dict[str, Any] | None:
        return await self._items.set_availability(item_id, is_available, restaurant_id)

    async def update_menu_item(
        self,
        item_id: str,
        fields: dict[str, Any],
        restaurant_id: str,
    ) -> dict[str, Any] | None:
        return await self._items.update(item_id, fields, restaurant_id)

    async def create_menu_item(
        self,
        category_id: str,
        fields: dict[str, Any],
        restaurant_id: str,
    ) -> dict[str, Any] | None:
        return await self._items.create(category_id, fields, restaurant_id)

    async def delete_menu_item(self, item_id: str, restaurant_id: str) -> bool:
        return await self._items.delete(item_id, restaurant_id)

    async def bulk_update_item_orders(
        self,
        category_id: str,
        restaurant_id: str,
        updates: list[dict[str, Any]],
    ) -> bool:
        return await self._items.reorder(category_id, restaurant_id, updates)

    async def import_full_restaurant(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._restaurants.import_full(payload)

    async def list_restaurants_for_user(
        self,
        user_id: str,
        is_superadmin: bool,
        current_slug: str | None = None,
    ) -> list[dict[str, Any]]:
        return await self._restaurants.list_for_user(user_id, is_superadmin, current_slug)

    async def patch_restaurant_settings(
        self,
        restaurant_id: str,
        *,
        banner_url: str | None | object = ...,
        qr_logo_url: str | None | object = ...,
        social_links: dict[str, object] | None | object = ...,
        default_locale: str | None | object = ...,
    ) -> dict[str, Any] | None:
        return await self._restaurants.patch_settings(
            restaurant_id,
            banner_url=banner_url,
            qr_logo_url=qr_logo_url,
            social_links=social_links,
            default_locale=default_locale,
        )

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
