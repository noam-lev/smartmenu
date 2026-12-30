"""Restaurants: settings, per-user listing and full-restaurant import."""

from __future__ import annotations

import logging
from typing import Any

from core.features import (
    DEFAULT_PLAN_TIER,
    effective_limit,
    plan_meets_feature,
)
from db.cleanup import rollback_restaurant
from db.mappers import (
    _as_dict,
    _as_list,
    _as_optional_dict,
    _as_optional_string,
    _first,
)
from db.stores.base import Store

logger = logging.getLogger(__name__)


# Menus come back embedded: one query for the restaurants and their menus, not one per restaurant.
_OWNER_LIST_SELECT = (
    "id,name,slug,is_active,settings,subscriptions(plan_tier,created_at),"
    "menus(id,name,slug,kind,sort_order,is_default,is_active,translations)"
)


class RestaurantStore(Store):
    async def import_full(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._run(self._import_full_restaurant_sync, payload)

    async def list_for_user(
        self,
        user_id: str,
        is_superadmin: bool,
        current_slug: str | None = None,
        limit_overrides: dict[str, dict[str, int]] | None = None,
    ) -> list[dict[str, Any]]:
        return await self._run(
            self._list_restaurants_for_user_sync, user_id, is_superadmin, current_slug, limit_overrides
        )

    async def patch_settings(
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
        return await self._run(
            self._patch_restaurant_settings_sync,
            restaurant_id,
            banner_url,
            qr_logo_url,
            social_links,
            default_locale,
            timezone,
            supported_locales,
            max_languages,
            currency,
        )

    def _patch_restaurant_settings_sync(
        self,
        restaurant_id: str,
        banner_url: str | None | object,
        qr_logo_url: str | None | object,
        social_links: dict[str, object] | None | object,
        default_locale: str | None | object,
        timezone: str | None | object = ...,
        supported_locales: list[str] | None | object = ...,
        max_languages: int | None = None,
        currency: str | None | object = ...,
    ) -> dict[str, Any] | None:
        from core.locales import LanguageLimitError, clean_locale_list, restaurant_languages
        from core.social_links import (
            apply_social_links_patch,
            parse_social_links_from_settings,
        )

        probe = (
            self._client.table("restaurants")
            .select("id,settings")
            .eq("id", restaurant_id)
            .limit(1)
            .execute()
        )
        row = _first(probe.data or [])
        if row is None:
            return None

        settings = _as_dict(row.get("settings"))
        if banner_url is not ...:
            settings["banner_image_url"] = banner_url
        if qr_logo_url is not ...:
            settings["qr_logo_url"] = qr_logo_url
        if social_links is not ...:
            if social_links is None:
                settings["social_links"] = {}
            else:
                current = parse_social_links_from_settings(settings)
                settings["social_links"] = apply_social_links_patch(
                    current,
                    social_links,
                )
        if default_locale is not ...:
            if default_locale is None:
                settings.pop("default_locale", None)
            else:
                settings["default_locale"] = str(default_locale).strip().lower()
        if supported_locales is not ... or default_locale is not ...:
            # The default language is always one of the restaurant's languages.
            requested = (
                clean_locale_list(supported_locales)
                if supported_locales is not ... and supported_locales is not None
                else restaurant_languages(settings)[1]
            )
            default, languages = restaurant_languages({**settings, "supported_locales": requested})
            if max_languages is not None and len(languages) > max_languages:
                raise LanguageLimitError(max_languages)
            settings["supported_locales"] = languages
            settings["default_locale"] = default
        if currency is not ...:
            if currency is None:
                settings.pop("currency", None)
            else:
                settings["currency"] = str(currency).strip().upper()
        if timezone is not ...:
            if timezone is None:
                settings.pop("timezone", None)
            else:
                settings["timezone"] = str(timezone).strip()

        response = (
            self._client.table("restaurants")
            .update({"settings": settings})
            .eq("id", restaurant_id)
            .execute()
        )
        updated_row = _first(response.data or [])
        if updated_row is None:
            return None

        return {
            "id": str(updated_row.get("id") or ""),
            "banner_url": _as_optional_string(settings.get("banner_image_url")),
            "settings": settings,
        }

    def _list_restaurants_for_user_sync(
        self,
        user_id: str,
        is_superadmin: bool,
        current_slug: str | None = None,
        limit_overrides: dict[str, dict[str, int]] | None = None,
    ) -> list[dict[str, Any]]:
        if is_superadmin:
            if not current_slug:
                return []
            response = (
                self._client.table("restaurants")
                .select(_OWNER_LIST_SELECT)
                .eq("slug", current_slug.lower())
                .eq("is_active", True)
                .limit(1)
                .execute()
            )
            restaurants = response.data or []
            role = "superadmin"
        else:
            membership_resp = (
                self._client.table("restaurant_members")
                .select("restaurant_id,role")
                .eq("user_id", user_id)
                .execute()
            )
            # Waiters do not manage anything, so their restaurant is not listed as theirs.
            memberships = [m for m in membership_resp.data or [] if m.get("role") != "staff"]
            if not memberships:
                return []

            membership_map: dict[str, str] = {}
            restaurant_ids: list[str] = []
            for row in memberships:
                rid = str(row.get("restaurant_id") or "")
                if rid:
                    restaurant_ids.append(rid)
                    membership_map[rid] = str(row.get("role") or "member")

            response = (
                self._client.table("restaurants")
                .select(_OWNER_LIST_SELECT)
                .in_("id", restaurant_ids)
                .eq("is_active", True)
                .order("name")
                .execute()
            )
            restaurants = response.data or []
            role = None

        result: list[dict[str, Any]] = []
        for restaurant in restaurants:
            rid = str(restaurant.get("id") or "")
            if not rid:
                continue

            menus = sorted(
                _as_list(restaurant.get("menus")),
                key=lambda m: (int(m.get("sort_order") or 0), str(m.get("name") or "")),
            )

            member_role = role if is_superadmin else membership_map.get(rid, "member")
            subs = sorted(
                _as_list(restaurant.get("subscriptions")),
                key=lambda r: str(r.get("created_at") or ""),
                reverse=True,
            )
            plan_tier = str((subs[0] if subs else {}).get("plan_tier") or DEFAULT_PLAN_TIER)

            result.append({
                "id": rid,
                "name": str(restaurant.get("name") or ""),
                "slug": str(restaurant.get("slug") or ""),
                "role": member_role,
                "multi_menu": is_superadmin or plan_meets_feature(plan_tier, "multi_menu"),
                "max_menus": effective_limit(
                    "enterprise" if is_superadmin else plan_tier, "max_menus", limit_overrides or {}
                ),
                "menus": [
                    {
                        "id": str(m.get("id") or ""),
                        "name": str(m.get("name") or ""),
                        "slug": str(m.get("slug") or ""),
                        "kind": str(m.get("kind") or "rotation"),
                        "is_default": bool(m.get("is_default")),
                        "is_active": bool(m.get("is_active")),
                        "translations": _as_optional_dict(m.get("translations")),
                    }
                    for m in menus
                    if m.get("id")
                ],
            })

        return result

    def _import_full_restaurant_sync(self, payload: dict[str, Any]) -> dict[str, Any]:
        restaurant_name = str(payload.get("restaurant_name") or "").strip()
        restaurant_slug = str(payload.get("restaurant_slug") or "").strip().lower()
        categories = payload.get("categories")
        if not restaurant_name:
            raise RuntimeError("restaurant_name is required.")
        if not restaurant_slug:
            raise RuntimeError("restaurant_slug is required.")
        if not isinstance(categories, list):
            raise RuntimeError("categories must be a list.")

        existing = (
            self._client.table("restaurants")
            .select("id")
            .eq("slug", restaurant_slug)
            .limit(1)
            .execute()
        )
        if _first(existing.data or []) is not None:
            raise RuntimeError(f"Restaurant slug already exists: {restaurant_slug}")

        restaurant_id = ""
        try:
            restaurant_id = self._insert_import_restaurant_row(restaurant_name, restaurant_slug)

            menu_insert = (
                self._client.table("menus")
                .insert(
                    {
                        "restaurant_id": restaurant_id,
                        "name": "Main Menu",
                        "is_active": True,
                        "translations": {},
                    }
                )
                .execute()
            )
            menu_row = _first(menu_insert.data or [])
            if menu_row is None:
                raise RuntimeError("Failed to create menu for imported restaurant.")
            menu_id = str(menu_row.get("id") or "")
            if not menu_id:
                raise RuntimeError("Created menu has no id.")

            inserted_categories = 0
            inserted_items = 0

            for category_index, category in enumerate(categories):
                if not isinstance(category, dict):
                    continue
                name_he = str(category.get("name_he") or "").strip()
                name_en = str(category.get("name_en") or "").strip()
                if not name_he:
                    continue

                category_insert = (
                    self._client.table("categories")
                    .insert(
                        {
                            "menu_id": menu_id,
                            "name": name_he,
                            "sort_order": category_index,
                            "is_visible": True,
                            "translations": {"en": {"name": name_en}},
                        }
                    )
                    .execute()
                )
                category_row = _first(category_insert.data or [])
                if category_row is None:
                    raise RuntimeError(f"Failed to create category: {name_he}")
                category_id = str(category_row.get("id") or "")
                if not category_id:
                    raise RuntimeError("Created category has no id.")
                inserted_categories += 1

                items = category.get("items")
                if not isinstance(items, list):
                    continue

                for item_index, item in enumerate(items):
                    if not isinstance(item, dict):
                        continue
                    item_name_he = str(item.get("name_he") or "").strip()
                    if not item_name_he:
                        continue

                    description_he_raw = item.get("description_he")
                    description_he = (
                        str(description_he_raw).strip()
                        if isinstance(description_he_raw, str)
                        else ""
                    )
                    description_en_raw = item.get("description_en")
                    description_en = (
                        str(description_en_raw).strip()
                        if isinstance(description_en_raw, str)
                        else ""
                    )

                    base_price = float(item.get("base_price") or 0)
                    item_insert = (
                        self._client.table("menu_items")
                        .insert(
                            {
                                "restaurant_id": restaurant_id,
                                "menu_id": menu_id,
                                "category_id": category_id,
                                "name": item_name_he,
                                "description": description_he,
                                "base_price": base_price,
                                "is_available": True,
                                "is_visible": True,
                                "sort_order": item_index,
                                "metadata": {},
                                "translations": {
                                    "en": {
                                        "name": str(item.get("name_en") or "").strip(),
                                        "description": description_en,
                                    }
                                },
                            }
                        )
                        .execute()
                    )
                    if _first(item_insert.data or []) is None:
                        raise RuntimeError(f"Failed to create item: {item_name_he}")
                    inserted_items += 1

            return {
                "restaurant_slug": restaurant_slug,
                "restaurant_name": restaurant_name,
                "categories_imported": inserted_categories,
                "items_imported": inserted_items,
            }
        except Exception as exc:
            rollback_restaurant(self._client, restaurant_id)
            raise RuntimeError(f"Restaurant import failed: {exc}") from exc

    def _insert_import_restaurant_row(self, restaurant_name: str, restaurant_slug: str) -> str:
        base_row = {
            "name": restaurant_name,
            "slug": restaurant_slug,
            "is_active": True,
            "settings": {
                "default_locale": "he",
                "supported_locales": ["he", "en"],
                "theme_color": "#111827",
                "currency": "ILS",
            },
        }
        try:
            response = self._client.table("restaurants").insert(
                {
                    **base_row,
                    "default_locale": "he",
                }
            ).execute()
        except Exception:
            # Some schemas store default_locale inside settings only.
            response = self._client.table("restaurants").insert(base_row).execute()

        inserted = _first(response.data or [])
        if inserted is None:
            raise RuntimeError("Failed to create restaurant.")
        restaurant_id = str(inserted.get("id") or "")
        if not restaurant_id:
            raise RuntimeError("Created restaurant has no id.")
        return restaurant_id
