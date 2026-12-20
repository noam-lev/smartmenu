"""Menu management for owners: list, create, rename, schedule, reorder, default, duplicate, delete.

Reading a menu's tree for diners/editors lives in menu_read.py; this store owns the menu rows
themselves (decision 16 in PROJECT_CONTEXT.md). Every method is scoped by restaurant_id and
addresses menus by their URL slug, which is unique within a restaurant.
"""

from __future__ import annotations

from typing import Any

from postgrest.exceptions import APIError

from core.menu_schedule import DEFAULT_TIMEZONE, ScheduleError, normalize_schedule
from core.menu_slug import DEFAULT_MENU_SLUG, slugify_menu_name, unique_slug
from db.mappers import _as_dict, _as_optional_dict, _first
from db.stores.base import Store

_MENU_COLUMNS = "id,name,slug,translations,kind,sort_order,is_default,is_active,schedule,updated_at"


class MenuError(Exception):
    """A menu operation was refused; `code` is a stable machine-readable reason."""

    def __init__(self, code: str, message: str | None = None) -> None:
        self.code = code
        super().__init__(message or code)


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row.get("id") or ""),
        "name": str(row.get("name") or ""),
        "slug": str(row.get("slug") or ""),
        "translations": _as_optional_dict(row.get("translations")),
        "kind": str(row.get("kind") or "rotation"),
        "sort_order": int(row.get("sort_order") or 0),
        "is_default": bool(row.get("is_default")),
        "is_active": row.get("is_active") is True,
        "schedule": row.get("schedule") if isinstance(row.get("schedule"), dict) else None,
        "last_updated": str(row.get("updated_at") or ""),
    }


def _rpc_error(exc: APIError) -> MenuError:
    message = str(getattr(exc, "message", "") or exc)
    for code in ("menu_limit", "slug_taken", "invalid_spec", "menu_not_found", "invalid_default"):
        if code in message:
            return MenuError(code)
    return MenuError("menu_failed", message)


class MenuStore(Store):
    # ------------------------------------------------------------------ reads
    async def list_menus(self, restaurant_id: str) -> list[dict[str, Any]]:
        return await self._run(self._list_sync, restaurant_id)

    def _rows(self, restaurant_id: str) -> list[dict[str, Any]]:
        data = (
            self._client.table("menus")
            .select(_MENU_COLUMNS)
            .eq("restaurant_id", restaurant_id)
            .execute()
            .data
            or []
        )
        return sorted(data, key=lambda m: (int(m.get("sort_order") or 0), str(m.get("id"))))

    async def get_timezone(self, restaurant_id: str) -> str:
        """The restaurant's schedule timezone (IANA name), or the platform default."""
        return await self._run(self._timezone_sync, restaurant_id)

    def _timezone_sync(self, restaurant_id: str) -> str:
        rows = (
            self._client.table("restaurants")
            .select("settings")
            .eq("id", restaurant_id)
            .limit(1)
            .execute()
            .data
            or []
        )
        tz = _as_dict(rows[0].get("settings")).get("timezone") if rows else None
        return tz.strip() if isinstance(tz, str) and tz.strip() else DEFAULT_TIMEZONE

    async def get_languages(self, restaurant_id: str) -> tuple[str, list[str]]:
        """(default language, all the restaurant's languages, default first)."""
        return await self._run(self._languages_sync, restaurant_id)

    def _languages_sync(self, restaurant_id: str) -> tuple[str, list[str]]:
        from core.locales import restaurant_languages

        rows = (
            self._client.table("restaurants")
            .select("settings")
            .eq("id", restaurant_id)
            .limit(1)
            .execute()
            .data
            or []
        )
        return restaurant_languages(rows[0].get("settings") if rows else None)

    def _list_sync(self, restaurant_id: str) -> list[dict[str, Any]]:
        return [_public(r) for r in self._rows(restaurant_id)]

    def _by_slug(self, restaurant_id: str, menu_slug: str | None) -> dict[str, Any] | None:
        """The menu with this slug, or the default menu when no slug is given."""
        rows = self._rows(restaurant_id)
        if menu_slug:
            return next((r for r in rows if r.get("slug") == menu_slug.strip().lower()), None)
        default = next((r for r in rows if r.get("is_default")), None)
        # Restaurants whose menus were all hidden when the migration ran have no default.
        return default or next((r for r in rows if r.get("is_active") is True), None)

    # ------------------------------------------------------------------ create / duplicate
    async def create(
        self, restaurant_id: str, spec: dict[str, Any], max_menus: int
    ) -> dict[str, Any]:
        return await self._run(self._create_sync, restaurant_id, spec, max_menus)

    def _prepare_spec(self, restaurant_id: str, spec: dict[str, Any]) -> dict[str, Any]:
        names = {k: v.strip() for k, v in (spec.get("names") or {}).items() if v and v.strip()}
        if not names:
            raise MenuError("invalid_spec", "A menu needs a name.")
        default_locale = self._restaurant_default_locale(restaurant_id)
        base_name = names.get(default_locale) or names.get("en") or next(iter(names.values()))
        slug_base = (
            slugify_menu_name(names.get("en", "")) or slugify_menu_name(base_name) or "menu"
        )
        taken = {str(r.get("slug")) for r in self._rows(restaurant_id)}
        out: dict[str, Any] = {
            "name": base_name,
            "slug": unique_slug(slug_base, taken),
            "translations": {loc: {"name": n} for loc, n in names.items()},
        }
        if spec.get("kind"):
            out["kind"] = spec["kind"]
        if spec.get("schedule") is not None:
            try:
                out["schedule"] = normalize_schedule(spec["schedule"])
            except ScheduleError as exc:
                raise MenuError("invalid_schedule", str(exc)) from exc
        if spec.get("is_active") is not None:
            out["is_active"] = bool(spec["is_active"])
        return out

    def _create_sync(
        self, restaurant_id: str, spec: dict[str, Any], max_menus: int
    ) -> dict[str, Any]:
        prepared = self._prepare_spec(restaurant_id, spec)
        try:
            resp = self._client.rpc(
                "create_menu",
                {"p_restaurant_id": restaurant_id, "p_spec": prepared, "p_max_menus": max_menus},
            ).execute()
        except APIError as exc:
            raise _rpc_error(exc) from exc
        return self._after_insert(restaurant_id, resp.data)

    async def create_with_content(
        self,
        restaurant_id: str,
        spec: dict[str, Any],
        content: dict[str, Any],
        max_menus: int,
    ) -> dict[str, Any]:
        """Create a menu and fill it (categories, items, variants) in one transaction.
        `content` has the same shape the restaurant create function takes (categories,
        item_images). Returns {menu, items_imported, categories_imported}."""
        return await self._run(self._create_with_content_sync, restaurant_id, spec, content, max_menus)

    def _create_with_content_sync(
        self, restaurant_id: str, spec: dict[str, Any], content: dict[str, Any], max_menus: int
    ) -> dict[str, Any]:
        prepared = self._prepare_spec(restaurant_id, spec)
        try:
            resp = self._client.rpc(
                "create_menu_with_content",
                {
                    "p_restaurant_id": restaurant_id,
                    "p_menu_spec": prepared,
                    "p_content": content,
                    "p_max_menus": max_menus,
                },
            ).execute()
        except APIError as exc:
            raise _rpc_error(exc) from exc
        data = resp.data[0] if isinstance(resp.data, list) and resp.data else resp.data
        if not isinstance(data, dict) or not data.get("menu_id"):
            raise MenuError("menu_failed", "Menu was not created.")
        return {
            "menu": self._after_insert(restaurant_id, data["menu_id"]),
            "items_imported": int(data.get("items_imported") or 0),
            "categories_imported": int(data.get("categories_imported") or 0),
        }

    async def duplicate(
        self,
        restaurant_id: str,
        menu_slug: str,
        spec: dict[str, Any],
        max_menus: int,
    ) -> dict[str, Any]:
        return await self._run(self._duplicate_sync, restaurant_id, menu_slug, spec, max_menus)

    def _duplicate_sync(
        self, restaurant_id: str, menu_slug: str, spec: dict[str, Any], max_menus: int
    ) -> dict[str, Any]:
        source = self._by_slug(restaurant_id, menu_slug)
        if source is None:
            raise MenuError("menu_not_found")
        if not spec.get("names"):
            default_locale = self._restaurant_default_locale(restaurant_id)
            spec = {**spec, "names": {default_locale: f"{source.get('name')} copy"}}
        prepared = self._prepare_spec(restaurant_id, spec)
        try:
            resp = self._client.rpc(
                "duplicate_menu",
                {"p_menu_id": source["id"], "p_spec": prepared, "p_max_menus": max_menus},
            ).execute()
        except APIError as exc:
            raise _rpc_error(exc) from exc
        return self._after_insert(restaurant_id, resp.data)

    def _after_insert(self, restaurant_id: str, new_id: Any) -> dict[str, Any]:
        new_id = str(new_id or "")
        row = next((r for r in self._rows(restaurant_id) if str(r.get("id")) == new_id), None)
        if row is None:
            raise MenuError("menu_failed", "Menu was not created.")
        return _public(row)

    # ------------------------------------------------------------------ update
    async def update(
        self, restaurant_id: str, menu_slug: str, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Patch a menu. `fields` keys (all optional): names {locale: name}, is_active, kind,
        schedule (None clears it), sort_order. Only keys present are touched."""
        return await self._run(self._update_sync, restaurant_id, menu_slug, fields)

    def _update_sync(
        self, restaurant_id: str, menu_slug: str, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        row = self._by_slug(restaurant_id, menu_slug)
        if row is None:
            return None
        patch: dict[str, Any] = {}

        if fields.get("names"):
            patch.update(self._rename_patch(restaurant_id, row, fields["names"]))
        if "is_active" in fields:
            patch["is_active"] = bool(fields["is_active"])
        if "kind" in fields:
            if fields["kind"] not in ("rotation", "parallel"):
                raise MenuError("invalid_spec", "kind must be rotation or parallel.")
            patch["kind"] = fields["kind"]
        if "schedule" in fields:
            try:
                patch["schedule"] = normalize_schedule(fields["schedule"])
            except ScheduleError as exc:
                raise MenuError("invalid_schedule", str(exc)) from exc
        if "sort_order" in fields:
            patch["sort_order"] = int(fields["sort_order"])

        if row.get("is_default"):
            if patch.get("is_active") is False or patch.get("kind") == "parallel":
                raise MenuError("default_menu_rules")
        if not patch:
            return _public(row)

        try:
            response = (
                self._client.table("menus")
                .update(patch)
                .eq("id", row["id"])
                .eq("restaurant_id", restaurant_id)
                .execute()
            )
        except APIError as exc:
            if "menus_default_visible_rotation" in str(exc):
                raise MenuError("default_menu_rules") from exc
            raise _rpc_error(exc) from exc
        updated = _first(response.data or [])
        return _public(updated) if updated else None

    def _rename_patch(
        self, restaurant_id: str, row: dict[str, Any], names: dict[str, str]
    ) -> dict[str, Any]:
        """Names per locale; the base name follows the restaurant's default locale and the
        URL slug follows the English name (or the base name when it is Latin), and stays
        put otherwise."""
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
            taken = {
                str(r.get("slug")) for r in self._rows(restaurant_id) if r.get("id") != row.get("id")
            }
            patch["slug"] = unique_slug(base, taken)
        return patch

    # ------------------------------------------------------------------ order / default / delete
    async def reorder(self, restaurant_id: str, menu_slugs: list[str]) -> bool:
        return await self._run(self._reorder_sync, restaurant_id, menu_slugs)

    def _reorder_sync(self, restaurant_id: str, menu_slugs: list[str]) -> bool:
        rows = self._rows(restaurant_id)
        by_slug = {str(r.get("slug")): r for r in rows}
        wanted = [s.strip().lower() for s in menu_slugs]
        if len(wanted) != len(set(wanted)) or set(wanted) != set(by_slug):
            return False
        for index, slug in enumerate(wanted):
            if int(by_slug[slug].get("sort_order") or 0) != index:
                self._client.table("menus").update({"sort_order": index}).eq(
                    "id", by_slug[slug]["id"]
                ).eq("restaurant_id", restaurant_id).execute()
        return True

    async def set_default(self, restaurant_id: str, menu_slug: str) -> dict[str, Any]:
        return await self._run(self._set_default_sync, restaurant_id, menu_slug)

    def _set_default_sync(self, restaurant_id: str, menu_slug: str) -> dict[str, Any]:
        row = self._by_slug(restaurant_id, menu_slug)
        if row is None:
            raise MenuError("menu_not_found")
        try:
            self._client.rpc(
                "set_default_menu", {"p_restaurant_id": restaurant_id, "p_menu_id": row["id"]}
            ).execute()
        except APIError as exc:
            raise _rpc_error(exc) from exc
        fresh = self._by_slug(restaurant_id, menu_slug)
        return _public(fresh or row)

    async def delete(self, restaurant_id: str, menu_slug: str) -> bool:
        return await self._run(self._delete_sync, restaurant_id, menu_slug)

    def _delete_sync(self, restaurant_id: str, menu_slug: str) -> bool:
        row = self._by_slug(restaurant_id, menu_slug)
        if row is None:
            return False
        if row.get("is_default"):
            raise MenuError("default_menu_rules")
        try:
            self._client.table("menus").delete().eq("id", row["id"]).eq(
                "restaurant_id", restaurant_id
            ).execute()
        except APIError as exc:
            text = str(exc)
            if "cannot_delete_default_menu" in text:
                raise MenuError("default_menu_rules") from exc
            if "order_lines" in text or "23503" in text:
                # Items of this menu were ordered; order history must keep pointing at them.
                raise MenuError("menu_has_orders") from exc
            raise MenuError("menu_failed", text) from exc
        return True
