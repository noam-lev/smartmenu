"""Superadmin operations on restaurants: listing, detail, settings, members, subscription."""

from __future__ import annotations

import logging
from typing import Any

from db.cleanup import rollback_restaurant
from db.mappers import _first
from db.stores.base import Store

logger = logging.getLogger(__name__)


class RestaurantNotFound(Exception):
    pass


class SlugTaken(Exception):
    pass


# Top-level paths of the frontend: a restaurant with one of these slugs would be
# shadowed by the route (e.g. /restaurants/<slug>/menus/..., /login).
RESERVED_SLUGS = frozenset(
    {"restaurants", "login", "auth", "superadmin", "admin", "api", "menus", "_next"}
)


class UpdateFailed(Exception):
    pass


class UserLookupError(Exception):
    pass


class OnboardFailed(Exception):
    """Onboarding failed; `message` is safe to show to the caller."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AdminStore(Store):
    async def resolve_restaurant_id(self, slug: str) -> str | None:
        return await self._run(self._resolve_restaurant_id_sync, slug)

    async def list_restaurants(
        self, search: str | None, is_active: bool | None, offset: int, limit: int
    ) -> dict[str, Any]:
        return await self._run(self._list_restaurants_sync, search, is_active, offset, limit)

    async def slug_available(self, slug: str) -> bool:
        return await self._run(self._slug_available_sync, slug)

    async def restaurant_detail(self, slug: str) -> dict[str, Any] | None:
        return await self._run(self._restaurant_detail_sync, slug)

    async def patch_restaurant(self, slug: str, fields: dict[str, Any]) -> str:
        """Apply a superadmin patch; returns the (possibly new) slug.

        Raises RestaurantNotFound, SlugTaken or UpdateFailed.
        """
        return await self._run(self._patch_restaurant_sync, slug, fields)

    async def list_members(self, restaurant_id: str) -> list[dict[str, Any]]:
        return await self._run(self._list_members_sync, restaurant_id)

    async def find_user_id_by_email(self, email: str) -> str | None:
        """Auth user id for an email ('' when found without id); raises UserLookupError."""
        return await self._run(self._find_user_id_by_email_sync, email)

    async def add_member(self, restaurant_id: str, user_id: str, role: str) -> bool:
        """Insert a membership; False when the user is already a member."""
        return await self._run(self._add_member_sync, restaurant_id, user_id, role)

    async def update_member_role(self, restaurant_id: str, user_id: str, role: str) -> bool:
        return await self._run(self._update_member_role_sync, restaurant_id, user_id, role)

    async def remove_member(self, restaurant_id: str, user_id: str) -> bool:
        return await self._run(self._remove_member_sync, restaurant_id, user_id)

    async def set_subscription(self, restaurant_id: str, plan_tier: str, status: str) -> None:
        await self._run(self._set_subscription_sync, restaurant_id, plan_tier, status)

    async def onboard(self, spec: dict[str, Any]) -> dict[str, Any]:
        """Create restaurant + menu + categories/items + owner + subscription atomically.

        `spec`: restaurant_name, restaurant_slug, categories (list of dicts), currency,
        default_locale, banner_image_url, qr_logo_url, item_images, owner_email, plan_tier.
        Raises SlugTaken or OnboardFailed; on failure everything created is rolled back.
        """
        return await self._run(self._onboard_sync, spec)

    # -- sync implementations (blocking supabase-py) --------------------------------

    def _resolve_restaurant_id_sync(self, slug: str) -> str | None:
        resp = (
            self._client.table("restaurants")
            .select("id")
            .eq("slug", slug.lower())
            .limit(1)
            .execute()
        )
        row = _first(resp.data or [])
        rid = str((row or {}).get("id") or "")
        return rid or None

    def _get_user_email(self, user_id: str) -> str | None:
        try:
            resp = self._client.auth.admin.get_user_by_id(user_id)
            user = getattr(resp, "user", None)
            return str(getattr(user, "email", "") or "") or None
        except Exception:
            return None

    def _members_with_emails(self, restaurant_id: str) -> list[dict[str, Any]]:
        resp = (
            self._client.table("restaurant_members")
            .select("user_id,role")
            .eq("restaurant_id", restaurant_id)
            .execute()
        )
        members = []
        for row in resp.data or []:
            uid = str(row.get("user_id") or "")
            members.append(
                {
                    "user_id": uid,
                    "role": str(row.get("role") or "member"),
                    "email": self._get_user_email(uid),
                }
            )
        return members

    def _list_restaurants_sync(
        self, search: str | None, is_active: bool | None, offset: int, limit: int
    ) -> dict[str, Any]:
        query = self._client.table("restaurants").select(
            "id,name,slug,is_active,created_at,settings",
            count="exact",
        )

        if search:
            term = search.strip()
            if term:
                query = query.or_(f"name.ilike.%{term}%,slug.ilike.%{term}%")

        if is_active is not None:
            query = query.eq("is_active", is_active)

        query = query.order("created_at", desc=True)
        query = query.range(offset, offset + limit - 1)
        resp = query.execute()

        restaurants = resp.data or []
        total = getattr(resp, "count", None) or len(restaurants)

        restaurant_ids = [str(r.get("id") or "") for r in restaurants if r.get("id")]

        member_counts: dict[str, int] = {}
        menu_counts: dict[str, dict[str, int]] = {}
        plan_map: dict[str, str] = {}

        if restaurant_ids:
            members_resp = (
                self._client.table("restaurant_members")
                .select("restaurant_id")
                .in_("restaurant_id", restaurant_ids)
                .execute()
            )
            for row in members_resp.data or []:
                rid = str(row.get("restaurant_id") or "")
                member_counts[rid] = member_counts.get(rid, 0) + 1

            menus_resp = (
                self._client.table("menus")
                .select("restaurant_id,is_active")
                .in_("restaurant_id", restaurant_ids)
                .execute()
            )
            for row in menus_resp.data or []:
                rid = str(row.get("restaurant_id") or "")
                if rid not in menu_counts:
                    menu_counts[rid] = {"total": 0, "active": 0}
                menu_counts[rid]["total"] += 1
                if row.get("is_active"):
                    menu_counts[rid]["active"] += 1

            subs_resp = (
                self._client.table("subscriptions")
                .select("restaurant_id,plan_tier")
                .in_("restaurant_id", restaurant_ids)
                .eq("status", "active")
                .execute()
            )
            for row in subs_resp.data or []:
                rid = str(row.get("restaurant_id") or "")
                plan_map[rid] = str(row.get("plan_tier") or "free")

        result = []
        for r in restaurants:
            rid = str(r.get("id") or "")
            mc = menu_counts.get(rid, {"total": 0, "active": 0})
            result.append(
                {
                    "id": rid,
                    "name": str(r.get("name") or ""),
                    "slug": str(r.get("slug") or ""),
                    "is_active": bool(r.get("is_active")),
                    "created_at": r.get("created_at"),
                    "plan_tier": plan_map.get(rid, "free"),
                    "member_count": member_counts.get(rid, 0),
                    "menu_count": mc["total"],
                    "active_menu_count": mc["active"],
                }
            )

        return {"restaurants": result, "total": total}

    def _slug_available_sync(self, slug: str) -> bool:
        if slug.lower() in RESERVED_SLUGS:
            return False
        resp = (
            self._client.table("restaurants")
            .select("id")
            .eq("slug", slug)
            .limit(1)
            .execute()
        )
        return not bool(resp.data)

    def _restaurant_detail_sync(self, slug: str) -> dict[str, Any] | None:
        resp = (
            self._client.table("restaurants")
            .select("id,name,slug,is_active,created_at,settings")
            .eq("slug", slug.lower())
            .limit(1)
            .execute()
        )
        restaurant = _first(resp.data or [])
        if not restaurant:
            return None

        rid = str(restaurant.get("id") or "")
        settings = restaurant.get("settings") or {}

        members = self._members_with_emails(rid)

        sub_resp = (
            self._client.table("subscriptions")
            .select("plan_tier,status")
            .eq("restaurant_id", rid)
            .limit(1)
            .execute()
        )
        sub_row = _first(sub_resp.data or [])
        subscription = {
            "plan_tier": str((sub_row or {}).get("plan_tier") or "free"),
            "status": str((sub_row or {}).get("status") or "none"),
        }

        menus_resp = (
            self._client.table("menus")
            .select("id,name,is_active")
            .eq("restaurant_id", rid)
            .order("name")
            .execute()
        )
        menus = []
        for m in menus_resp.data or []:
            mid = str(m.get("id") or "")
            items_resp = (
                self._client.table("menu_items")
                .select("id", count="exact")
                .eq("menu_id", mid)
                .execute()
            )
            item_count = getattr(items_resp, "count", None) or len(items_resp.data or [])
            menus.append(
                {
                    "id": mid,
                    "name": str(m.get("name") or ""),
                    "is_active": bool(m.get("is_active")),
                    "item_count": item_count,
                }
            )

        return {
            "restaurant": {
                "id": rid,
                "name": str(restaurant.get("name") or ""),
                "slug": str(restaurant.get("slug") or ""),
                "is_active": bool(restaurant.get("is_active")),
                "created_at": restaurant.get("created_at"),
                "theme_color": str(settings.get("theme_color") or "#111827"),
                "currency": str(settings.get("currency") or "ILS"),
                "default_locale": settings.get("default_locale"),
                "translations": settings.get("translations"),
                "banner_image_url": settings.get("banner_image_url"),
                "social_links": settings.get("social_links"),
            },
            "members": members,
            "subscription": subscription,
            "menus": menus,
        }

    def _patch_restaurant_sync(self, slug: str, fields: dict[str, Any]) -> str:
        resp = (
            self._client.table("restaurants")
            .select("id,name,slug,settings")
            .eq("slug", slug.lower())
            .limit(1)
            .execute()
        )
        row = _first(resp.data or [])
        if not row:
            raise RestaurantNotFound(slug)

        rid = str(row.get("id") or "")
        current_settings = row.get("settings") or {}
        db_updates: dict[str, Any] = {}

        if "name" in fields and fields["name"]:
            db_updates["name"] = fields["name"]
            locale = str(current_settings.get("default_locale") or "he")
            translations = dict(current_settings.get("translations") or {})
            locale_block = dict(translations.get(locale) or {})
            locale_block["name"] = fields["name"]
            translations[locale] = locale_block
            current_settings["translations"] = translations

        if "slug" in fields and fields["slug"]:
            new_slug = fields["slug"]
            if new_slug != slug.lower():
                if new_slug in RESERVED_SLUGS:
                    raise SlugTaken(new_slug)
                dup_resp = (
                    self._client.table("restaurants")
                    .select("id")
                    .eq("slug", new_slug)
                    .limit(1)
                    .execute()
                )
                if dup_resp.data:
                    raise SlugTaken(new_slug)
            db_updates["slug"] = new_slug

        if "is_active" in fields:
            db_updates["is_active"] = fields["is_active"]

        settings_keys = {"theme_color", "currency", "default_locale"}
        for key in settings_keys:
            if key in fields and fields[key] is not None:
                current_settings[key] = fields[key]

        db_updates["settings"] = current_settings

        update_resp = (
            self._client.table("restaurants").update(db_updates).eq("id", rid).execute()
        )
        updated = _first(update_resp.data or [])
        if not updated:
            raise UpdateFailed(slug)

        return str(updated.get("slug") or slug)

    def _list_members_sync(self, restaurant_id: str) -> list[dict[str, Any]]:
        return self._members_with_emails(restaurant_id)

    def _lookup_auth_user_id(self, email: str) -> str | None:
        """Scan Supabase auth users (paginated) for an exact, case-insensitive email match.

        supabase-auth's `list_users` returns a plain list of users in current versions
        (older ones wrapped it in an object with `.users`); accept both, and page through
        all users instead of only looking at the first page.
        """
        per_page = 200
        for page in range(1, 101):
            resp = self._client.auth.admin.list_users(page=page, per_page=per_page)
            users = resp if isinstance(resp, list) else (getattr(resp, "users", []) or [])
            for u in users:
                if str(getattr(u, "email", "") or "").lower() == email:
                    return str(getattr(u, "id", "") or "")
            if len(users) < per_page:
                return None
        return None

    def _find_user_id_by_email_sync(self, email: str) -> str | None:
        try:
            return self._lookup_auth_user_id(email)
        except Exception as exc:
            logger.error("Failed to list users for email lookup: %s", exc)
            raise UserLookupError(str(exc)) from exc

    def _add_member_sync(self, restaurant_id: str, user_id: str, role: str) -> bool:
        dup_resp = (
            self._client.table("restaurant_members")
            .select("user_id")
            .eq("restaurant_id", restaurant_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if dup_resp.data:
            return False

        self._client.table("restaurant_members").insert(
            {"restaurant_id": restaurant_id, "user_id": user_id, "role": role}
        ).execute()
        return True

    def _update_member_role_sync(self, restaurant_id: str, user_id: str, role: str) -> bool:
        resp = (
            self._client.table("restaurant_members")
            .update({"role": role})
            .eq("restaurant_id", restaurant_id)
            .eq("user_id", user_id)
            .execute()
        )
        return bool(resp.data)

    def _remove_member_sync(self, restaurant_id: str, user_id: str) -> bool:
        resp = (
            self._client.table("restaurant_members")
            .delete()
            .eq("restaurant_id", restaurant_id)
            .eq("user_id", user_id)
            .execute()
        )
        return bool(resp.data)

    def _set_subscription_sync(self, restaurant_id: str, plan_tier: str, status: str) -> None:
        existing = (
            self._client.table("subscriptions")
            .select("restaurant_id")
            .eq("restaurant_id", restaurant_id)
            .limit(1)
            .execute()
        )
        if existing.data:
            self._client.table("subscriptions").update(
                {"plan_tier": plan_tier, "status": status}
            ).eq("restaurant_id", restaurant_id).execute()
        else:
            self._client.table("subscriptions").insert(
                {"restaurant_id": restaurant_id, "plan_tier": plan_tier, "status": status}
            ).execute()

    def _onboard_sync(self, spec: dict[str, Any]) -> dict[str, Any]:
        slug = spec["restaurant_slug"]
        name = spec["restaurant_name"].strip()
        if not name:
            raise OnboardFailed("restaurant_name is required.")
        if not slug:
            raise OnboardFailed("restaurant_slug is required.")
        if slug.lower() in RESERVED_SLUGS:
            raise SlugTaken(slug)

        existing = (
            self._client.table("restaurants").select("id").eq("slug", slug).limit(1).execute()
        )
        if existing.data:
            raise SlugTaken(slug)

        default_locale = spec.get("default_locale")
        default_loc = str(default_locale or "he").strip().lower()
        supported = ["en", "he"] if default_loc == "en" else ["he", "en"]
        settings: dict[str, Any] = {
            "default_locale": default_locale,
            "supported_locales": supported,
            "currency": spec.get("currency"),
            "theme_color": "#111827",
        }
        if spec.get("banner_image_url"):
            settings["banner_image_url"] = spec["banner_image_url"]
        if spec.get("qr_logo_url"):
            settings["qr_logo_url"] = spec["qr_logo_url"]

        rest_resp = (
            self._client.table("restaurants")
            .insert({"name": name, "slug": slug, "is_active": True, "settings": settings})
            .execute()
        )
        restaurant_row = _first(rest_resp.data or [])
        if not restaurant_row:
            raise OnboardFailed("Failed to create restaurant.")
        restaurant_id = str(restaurant_row.get("id") or "")

        try:
            return self._onboard_children(spec, restaurant_id, slug, name)
        except Exception as exc:
            failures = rollback_restaurant(self._client, restaurant_id)
            if failures:
                logger.error("Onboarding of %s failed and rollback was incomplete: %s", slug, failures)
            if isinstance(exc, OnboardFailed) and failures == []:
                raise
            logger.exception("Onboarding of %s failed; rolled back", slug)
            raise OnboardFailed("Failed to onboard restaurant; no data was saved.") from exc

    def _onboard_children(
        self, spec: dict[str, Any], restaurant_id: str, slug: str, name: str
    ) -> dict[str, Any]:
        menu_resp = (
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
        menu_row = _first(menu_resp.data or [])
        if not menu_row:
            raise OnboardFailed("Failed to create menu.")
        menu_id = str(menu_row.get("id") or "")

        item_images = spec.get("item_images") or {}
        inserted_categories = 0
        inserted_items = 0

        for cat_idx, cat_dict in enumerate(spec.get("categories") or []):
            name_he = str(cat_dict.get("name_he") or "").strip()
            name_en = str(cat_dict.get("name_en") or "").strip()
            if not name_he:
                continue

            cat_resp = (
                self._client.table("categories")
                .insert(
                    {
                        "menu_id": menu_id,
                        "name": name_he,
                        "sort_order": cat_idx,
                        "is_visible": True,
                        "translations": {"en": {"name": name_en}},
                    }
                )
                .execute()
            )
            cat_row = _first(cat_resp.data or [])
            if not cat_row:
                continue
            category_id = str(cat_row.get("id") or "")
            inserted_categories += 1

            for item_idx, item in enumerate(cat_dict.get("items") or []):
                item_name_he = str(item.get("name_he") or "").strip()
                if not item_name_he:
                    continue

                desc_he = str(item.get("description_he") or "").strip() if item.get("description_he") else ""
                desc_en = str(item.get("description_en") or "").strip() if item.get("description_en") else ""
                base_price = float(item.get("base_price") or 0)
                image_url = item_images.get(f"{cat_idx}-{item_idx}")

                self._client.table("menu_items").insert(
                    {
                        "restaurant_id": restaurant_id,
                        "menu_id": menu_id,
                        "category_id": category_id,
                        "name": item_name_he,
                        "description": desc_he,
                        "base_price": base_price,
                        "is_available": True,
                        "is_visible": True,
                        "sort_order": item_idx,
                        "image_url": image_url,
                        "metadata": {},
                        "translations": {
                            "en": {
                                "name": str(item.get("name_en") or "").strip(),
                                "description": desc_en,
                            }
                        },
                    }
                ).execute()
                inserted_items += 1

        owner_user_id = self._link_owner(restaurant_id, spec.get("owner_email"))

        self._client.table("subscriptions").insert(
            {
                "restaurant_id": restaurant_id,
                "plan_tier": spec.get("plan_tier") or "free",
                "status": "active",
            }
        ).execute()

        return {
            "success": True,
            "restaurant_slug": slug,
            "restaurant_name": name,
            "categories_imported": inserted_categories,
            "items_imported": inserted_items,
            "owner_linked": bool(owner_user_id),
        }

    def _link_owner(self, restaurant_id: str, owner_email: str | None) -> str | None:
        if not owner_email:
            return None
        email = owner_email.strip().lower()
        owner_user_id: str | None = None
        try:
            owner_user_id = self._lookup_auth_user_id(email)
        except Exception as exc:
            logger.warning("Failed to look up user by email: %s", exc)

        if not owner_user_id:
            try:
                invite_resp = self._client.auth.admin.invite_user_by_email(email)
                invited_user = getattr(invite_resp, "user", None)
                owner_user_id = str(getattr(invited_user, "id", "") or "") if invited_user else None
            except Exception as exc:
                logger.warning("Failed to invite user %s: %s", email, exc)

        if owner_user_id:
            self._client.table("restaurant_members").insert(
                {"restaurant_id": restaurant_id, "user_id": owner_user_id, "role": "owner"}
            ).execute()
        return owner_user_id
