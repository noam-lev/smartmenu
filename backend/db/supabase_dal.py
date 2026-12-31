"""SupabaseDAL: thin facade over the per-aggregate stores in db/stores/."""

from typing import Any

from supabase import Client

from db.repository import MenuRepository
from db.stores.base import Store
from db.stores.categories import CategoryStore
from db.stores.items import ItemStore
from db.stores.menu_read import MenuReadStore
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
        self._menu_read = MenuReadStore(client, self._modifiers)

    async def get_fat_menu_by_slug(
        self,
        slug: str,
        menu_slug: str | None = None,
        *,
        scheduled: bool = False,
        include_hidden: bool = False,
    ) -> MenuPayload | None:
        return await self._menu_read.get_fat_menu_by_slug(
            slug, menu_slug, scheduled=scheduled, include_hidden=include_hidden
        )

    async def diagnose_menu_not_found_reason(self, slug: str) -> str:
        return await self._menu_read.diagnose_not_found_reason(slug)

    async def get_restaurant_id_by_slug(self, slug: str) -> str | None:
        return await self._menu_read.restaurant_id_by_slug(slug)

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

    async def delete_category(self, category_id: str, restaurant_id: str) -> bool:
        return await self._categories.delete(category_id, restaurant_id)

    async def update_categories_order(
        self,
        restaurant_id: str,
        category_ids: list[str],
        menu_slug: str | None = None,
    ) -> bool:
        return await self._categories.reorder(restaurant_id, category_ids, menu_slug)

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
        limit_overrides: dict[str, dict[str, int]] | None = None,
    ) -> list[dict[str, Any]]:
        return await self._restaurants.list_for_user(user_id, is_superadmin, current_slug, limit_overrides)

    async def patch_restaurant_settings(
        self,
        restaurant_id: str,
        *,
        banner_url: str | None | object = ...,
        qr_logo_url: str | None | object = ...,
        social_links: dict[str, object] | None | object = ...,
        default_locale: str | None | object = ...,
        timezone: str | None | object = ...,
        supported_locales: list[str] | None | object = ...,
        max_languages: int | None = None,
        currency: str | None | object = ...,
    ) -> dict[str, Any] | None:
        return await self._restaurants.patch_settings(
            restaurant_id,
            banner_url=banner_url,
            qr_logo_url=qr_logo_url,
            social_links=social_links,
            default_locale=default_locale,
            timezone=timezone,
            supported_locales=supported_locales,
            max_languages=max_languages,
            currency=currency,
        )
