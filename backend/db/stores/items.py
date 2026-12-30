"""Menu items: create, patch, availability, delete, reorder (and lone-variant price sync)."""

from __future__ import annotations

from typing import Any

from core.dietary_icons import merge_dietary_icons_into_metadata
from db.mappers import (
    _as_dict,
    _as_list,
    _as_optional_dict,
    _as_optional_string,
    _as_string_list,
    _first,
    _sorted_variants,
    _to_float,
)
from db.stores.base import Store


class ItemStore(Store):
    async def set_availability(
        self, item_id: str, is_available: bool, restaurant_id: str
    ) -> dict[str, Any] | None:
        return await self.update(item_id, {"is_available": is_available}, restaurant_id)

    async def update(
        self, item_id: str, fields: dict[str, Any], restaurant_id: str
    ) -> dict[str, Any] | None:
        updated = await self._run(self._apply_menu_item_patch, item_id, fields, restaurant_id)
        if updated is None:
            return None
        return await self._run(self._fetch_menu_item_patch_snapshot, item_id, restaurant_id)

    async def create(
        self, category_id: str, fields: dict[str, Any], restaurant_id: str
    ) -> dict[str, Any] | None:
        resolved = await self._run(self._resolve_category_restaurant_menu, category_id)
        if resolved is None:
            return None

        category_restaurant_id, menu_id = resolved
        # Tenant isolation: the category must belong to the caller's restaurant.
        if category_restaurant_id != restaurant_id:
            return None
        next_sort = await self._run(self._next_sort_order_for_category, category_id)

        description = fields.get("description")
        dietary_icons = fields.get("dietary_icons")
        metadata = merge_dietary_icons_into_metadata({}, dietary_icons)
        sizes = fields.get("sizes") or []
        base_price = min(float(s["price"]) for s in sizes) if sizes else float(fields["base_price"])
        row = {
            "restaurant_id": restaurant_id,
            "menu_id": menu_id,
            "category_id": category_id,
            "name": fields["name"],
            "description": description if isinstance(description, str) else "",
            "base_price": base_price,
            "image_url": _as_optional_string(fields.get("image_url")),
            "is_available": True,
            "is_visible": True,
            "sort_order": next_sort,
            "metadata": metadata,
            "translations": fields.get("translations") or {},
        }

        inserted = await self._run(self._insert_menu_item_row, row)
        if inserted is None:
            return None

        item_id = str(inserted.get("id") or "")
        if not item_id:
            return None

        if sizes:
            await self._run(self._set_sizes, item_id, restaurant_id, sizes, base_price)

        return await self._run(self._fetch_menu_item_owner_snapshot_full, item_id)

    async def delete(self, item_id: str, restaurant_id: str) -> bool:
        return await self._run(self._delete_menu_item_row, item_id, restaurant_id)

    async def reorder(
        self, category_id: str, restaurant_id: str, updates: list[dict[str, Any]]
    ) -> bool:
        return await self._run(
            self._bulk_update_item_orders_sync, category_id, restaurant_id, updates
        )

    def _apply_menu_item_patch(
        self,
        item_id: str,
        fields: dict[str, Any],
        restaurant_id: str,
    ) -> dict[str, Any] | None:
        patch_fields = dict(fields)
        sizes = patch_fields.pop("sizes", None)
        if sizes:  # base_price follows the cheapest size
            patch_fields.pop("base_price", None)
        if "dietary_icons" in patch_fields:
            dietary_icons = patch_fields.pop("dietary_icons")
            current_meta = self._fetch_menu_item_metadata(item_id, restaurant_id) or {}
            patch_fields["metadata"] = merge_dietary_icons_into_metadata(
                current_meta,
                dietary_icons,
            )

        updated: dict[str, Any] | None = None
        if patch_fields:
            response = (
                self._client.table("menu_items")
                .update(patch_fields)
                .eq("id", item_id)
                .eq("restaurant_id", restaurant_id)
                .execute()
            )
            updated = _first(response.data or []) if response.data else None
            if updated is None:
                return None
        if sizes is not None:
            price = patch_fields.get("base_price", (updated or {}).get("base_price"))
            if not self._set_sizes(item_id, restaurant_id, sizes, price):
                return None
            return updated or {"id": item_id}
        if updated is not None and "base_price" in patch_fields:
            self._sync_single_variant_price(item_id, patch_fields["base_price"])
        return updated

    def _set_sizes(
        self, item_id: str, restaurant_id: str, sizes: list[dict[str, Any]], price: Any
    ) -> bool:
        """Replace the item's sizes (empty list: back to a single price) in one transaction."""
        response = self._client.rpc(
            "set_item_variants",
            {"p_restaurant_id": restaurant_id, "p_item_id": item_id, "p_sizes": sizes, "p_price": price},
        ).execute()
        return bool(response.data)

    def _sync_single_variant_price(self, item_id: str, base_price: Any) -> None:
        """Keep a lone variant's price equal to base_price (owners edit base only).

        Items with several variants (sizes) are left untouched.
        """
        response = (
            self._client.table("item_variants")
            .select("id")
            .eq("menu_item_id", item_id)
            .execute()
        )
        rows = response.data or []
        if len(rows) == 1:
            (
                self._client.table("item_variants")
                .update({"price": base_price})
                .eq("id", rows[0]["id"])
                .execute()
            )

    def _fetch_menu_item_metadata(
        self,
        item_id: str,
        restaurant_id: str,
    ) -> dict[str, Any] | None:
        response = (
            self._client.table("menu_items")
            .select("metadata")
            .eq("id", item_id)
            .eq("restaurant_id", restaurant_id)
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return None
        metadata = _as_dict(row.get("metadata"))
        return metadata if metadata else {}

    def _fetch_menu_item_patch_snapshot(
        self,
        item_id: str,
        restaurant_id: str,
    ) -> dict[str, Any] | None:
        response = (
            self._client.table("menu_items")
            .select(
                "id,name,description,base_price,is_available,is_visible,image_url,metadata,translations"
            )
            .eq("id", item_id)
            .eq("restaurant_id", restaurant_id)
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return None
        metadata = _as_dict(row.get("metadata"))
        image_val = row.get("image_url")
        image_out: str | None
        if isinstance(image_val, str) and image_val.strip():
            image_out = image_val.strip()
        else:
            image_out = None
        return {
            "id": str(row.get("id") or ""),
            "name": str(row.get("name") or ""),
            "description": str(row.get("description") or ""),
            "base_price": _to_float(row.get("base_price")),
            "is_available": bool(row.get("is_available")),
            "is_visible": row.get("is_visible") is not False,
            "image_url": image_out,
            "tags": _as_string_list(metadata.get("tags")),
            "metadata": metadata if metadata else None,
            "translations": _as_optional_dict(row.get("translations")),
        }

    def _resolve_category_restaurant_menu(
        self,
        category_id: str,
    ) -> tuple[str, str] | None:
        cat_resp = (
            self._client.table("categories")
            .select("menu_id")
            .eq("id", category_id)
            .limit(1)
            .execute()
        )
        cat_row = _first(cat_resp.data or [])
        if not cat_row:
            return None

        menu_id = str(cat_row.get("menu_id") or "")
        if not menu_id:
            return None

        menu_resp = (
            self._client.table("menus")
            .select("restaurant_id")
            .eq("id", menu_id)
            .limit(1)
            .execute()
        )
        menu_row = _first(menu_resp.data or [])
        if not menu_row:
            return None

        restaurant_id = str(menu_row.get("restaurant_id") or "")
        if not restaurant_id:
            return None

        return restaurant_id, menu_id

    def _next_sort_order_for_category(self, category_id: str) -> int:
        response = (
            self._client.table("menu_items")
            .select("sort_order")
            .eq("category_id", category_id)
            .order("sort_order", desc=True)
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return 0

        return int(row.get("sort_order") or 0) + 1

    def _insert_menu_item_row(self, row: dict[str, Any]) -> dict[str, Any] | None:
        response = self._client.table("menu_items").insert(row).execute()
        return _first(response.data or [])

    def _delete_menu_item_row(self, item_id: str, restaurant_id: str) -> bool:
        probe = (
            self._client.table("menu_items")
            .select("id")
            .eq("id", item_id)
            .eq("restaurant_id", restaurant_id)
            .limit(1)
            .execute()
        )
        if _first(probe.data or []) is None:
            return False

        self._client.table("menu_items").delete().eq("id", item_id).eq(
            "restaurant_id",
            restaurant_id,
        ).execute()
        return True

    def _fetch_menu_item_owner_snapshot_full(self, item_id: str) -> dict[str, Any] | None:
        response = (
            self._client.table("menu_items")
            .select(
                """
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
                item_variants(*)
                """
            )
            .eq("id", item_id)
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return None

        metadata = _as_dict(row.get("metadata"))
        variants = [
            {
                "id": str(v.get("id") or ""),
                "name": str(v.get("name") or ""),
                "price": _to_float(v.get("price")),
                "translations": _as_optional_dict(v.get("translations")),
            }
            for v in _sorted_variants(row.get("item_variants"))
        ]

        image_val = row.get("image_url")
        image_out: str | None
        if isinstance(image_val, str) and image_val.strip():
            image_out = image_val.strip()
        else:
            image_out = None

        return {
            "id": str(row.get("id") or ""),
            "name": str(row.get("name") or ""),
            "description": str(row.get("description") or ""),
            "base_price": _to_float(row.get("base_price")),
            "is_available": bool(row.get("is_available")),
            "is_visible": row.get("is_visible") is not False,
            "sort_order": int(row.get("sort_order") or 0),
            "image_url": image_out,
            "tags": _as_string_list(metadata.get("tags")),
            "metadata": metadata if metadata else None,
            "translations": _as_optional_dict(row.get("translations")),
            "variants": variants,
            "upsell_rules": [],
        }

    def _bulk_update_item_orders_sync(
        self,
        category_id: str,
        restaurant_id: str,
        updates: list[dict[str, Any]],
    ) -> bool:
        if self._category_restaurant_id(category_id) != restaurant_id:
            return False

        requested_ids: list[str] = []
        for u in updates:
            iid = str(u.get("item_id") or "")
            if not iid:
                return False
            requested_ids.append(iid)

        if len(requested_ids) != len(set(requested_ids)):
            return False

        probe = (
            self._client.table("menu_items")
            .select("id,category_id,restaurant_id")
            .eq("category_id", category_id)
            .in_("id", requested_ids)
            .execute()
        )
        rows = probe.data or []
        if len(rows) != len(set(requested_ids)):
            return False

        for row in rows:
            if str(row.get("restaurant_id") or "") != restaurant_id:
                return False

        for entry in updates:
            item_id = str(entry["item_id"])
            sort_order = int(entry["sort_order"])
            self._client.table("menu_items").update({"sort_order": sort_order}).eq(
                "id", item_id
            ).eq("restaurant_id", restaurant_id).eq("category_id", category_id).execute()

        return True
