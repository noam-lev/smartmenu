"""Modifier groups ("Extras", "Size", ...) and their assignment to menu items."""

from __future__ import annotations

import logging
from typing import Any

from postgrest.exceptions import APIError

from db.mappers import _as_list, _first
from db.stores.base import Store

logger = logging.getLogger(__name__)

_MODIFIER_ASSIGNMENT_SELECT_HINTS = """
menu_item_id,
sort_order,
min_select_override,
max_select_override,
modifier_groups!menu_item_modifier_groups_modifier_group_id_fkey(
    id,
    restaurant_id,
    name,
    translations,
    selection_mode,
    min_select,
    max_select,
    is_active,
    sort_order,
    modifier_options!modifier_options_modifier_group_id_fkey(
        id,
        name,
        translations,
        price_delta,
        is_default,
        is_available,
        sort_order
    )
)
"""

_MODIFIER_ASSIGNMENT_SELECT_PLAIN = """
menu_item_id,
sort_order,
min_select_override,
max_select_override,
modifier_groups(
    id,
    restaurant_id,
    name,
    translations,
    selection_mode,
    min_select,
    max_select,
    is_active,
    sort_order,
    modifier_options(
        id,
        name,
        translations,
        price_delta,
        is_default,
        is_available,
        sort_order
    )
)
"""

_MENU_ITEM_IDS_BATCH_SIZE = 80


def _next_sort_order(top_row: dict[str, Any] | None) -> int:
    """Sort order after the current highest row (0 for the first). 0 is a valid value."""
    if not top_row or top_row.get("sort_order") is None:
        return 0
    return int(top_row["sort_order"]) + 1


class ModifierStore(Store):
    async def list_groups(self, restaurant_id: str) -> list[dict[str, Any]]:
        return await self._run(self._list_modifier_groups_sync, restaurant_id)

    async def create_group_atomic(
        self,
        restaurant_id: str,
        attach_to_item_id: str,
        fields: dict[str, Any],
    ) -> str | None:
        return await self._run(
            self._create_modifier_group_atomic_sync, restaurant_id, attach_to_item_id, fields
        )

    async def attach(self, menu_item_id: str, modifier_group_id: str, restaurant_id: str) -> bool:
        return await self._run(
            self._attach_modifier_group_sync, menu_item_id, modifier_group_id, restaurant_id
        )

    async def detach(self, menu_item_id: str, modifier_group_id: str, restaurant_id: str) -> bool:
        return await self._run(
            self._detach_modifier_group_sync, menu_item_id, modifier_group_id, restaurant_id
        )

    async def update_group(self, group_id: str, restaurant_id: str, fields: dict[str, Any]) -> bool:
        return await self._run(self._update_modifier_group_sync, group_id, restaurant_id, fields)

    async def delete_group(self, group_id: str, restaurant_id: str) -> str | None:
        return await self._run(self._delete_modifier_group_sync, group_id, restaurant_id)

    def fetch_assignments_by_item_ids(
        self,
        item_ids: list[str],
    ) -> dict[str, list[dict[str, Any]]]:
        """Load junction + groups + options in a separate query (avoids menu_items embed)."""
        if not item_ids:
            return {}

        by_item: dict[str, list[dict[str, Any]]] = {}
        for offset in range(0, len(item_ids), _MENU_ITEM_IDS_BATCH_SIZE):
            batch = item_ids[offset : offset + _MENU_ITEM_IDS_BATCH_SIZE]
            rows = self._fetch_modifier_assignment_rows(batch)
            for row in rows:
                item_id = str(row.get("menu_item_id") or "")
                if not item_id:
                    continue
                by_item.setdefault(item_id, []).append(row)

        for assignments in by_item.values():
            assignments.sort(
                key=lambda row: (
                    int(row.get("sort_order") or 0),
                    str(row.get("id") or ""),
                ),
            )

        return by_item

    def _fetch_modifier_assignment_rows(self, item_ids: list[str]) -> list[dict[str, Any]]:
        for select_graph in (
            _MODIFIER_ASSIGNMENT_SELECT_HINTS,
            _MODIFIER_ASSIGNMENT_SELECT_PLAIN,
        ):
            try:
                response = (
                    self._client.table("menu_item_modifier_groups")
                    .select(select_graph)
                    .in_("menu_item_id", item_ids)
                    .execute()
                )
                return list(response.data or [])
            except APIError as error:
                logger.warning(
                    "Modifier assignment fetch failed (batch=%s): %s",
                    len(item_ids),
                    error,
                )
        return []

    def _modifier_attachment_counts(self, restaurant_id: str) -> dict[str, int]:
        groups = (
            self._client.table("modifier_groups")
            .select("id")
            .eq("restaurant_id", restaurant_id)
            .execute()
        )
        group_ids = [str(row.get("id")) for row in (groups.data or []) if row.get("id")]
        if not group_ids:
            return {}

        links = (
            self._client.table("menu_item_modifier_groups")
            .select("modifier_group_id, menu_item_id")
            .in_("modifier_group_id", group_ids)
            .execute()
        )
        counts: dict[str, set[str]] = {}
        for row in links.data or []:
            gid = str(row.get("modifier_group_id") or "")
            iid = str(row.get("menu_item_id") or "")
            if gid and iid:
                counts.setdefault(gid, set()).add(iid)
        return {gid: len(items) for gid, items in counts.items()}

    def _list_modifier_groups_sync(self, restaurant_id: str) -> list[dict[str, Any]]:
        response = (
            self._client.table("modifier_groups")
            .select(
                "id, name, translations, selection_mode, min_select, max_select, sort_order, "
                "modifier_options(id, name, translations, price_delta, is_default, is_available, sort_order)"
            )
            .eq("restaurant_id", restaurant_id)
            .order("name")
            .execute()
        )
        attachment_counts = self._modifier_attachment_counts(restaurant_id)
        rows: list[dict[str, Any]] = []
        for group in response.data or []:
            gid = str(group.get("id") or "")
            options = sorted(
                _as_list(group.get("modifier_options")),
                key=lambda row: (
                    int(row.get("sort_order") or 0),
                    str(row.get("id") or ""),
                ),
            )
            rows.append(
                {
                    "id": gid,
                    "name": str(group.get("name") or ""),
                    "selection_mode": str(group.get("selection_mode") or "single"),
                    "min_select": int(group.get("min_select") or 0),
                    "max_select": int(group.get("max_select") or 1),
                    "sort_order": int(group.get("sort_order") or 0),
                    "translations": group.get("translations"),
                    "options": options,
                    "attached_item_count": attachment_counts.get(gid, 0),
                }
            )
        return rows

    def _create_modifier_group_atomic_sync(
        self,
        restaurant_id: str,
        attach_to_item_id: str,
        fields: dict[str, Any],
    ) -> str | None:
        if self._menu_item_restaurant_id(attach_to_item_id) != restaurant_id:
            return None

        options = fields.get("options") or []
        if not isinstance(options, list) or len(options) < 1:
            return None

        selection_mode = str(fields.get("selection_mode") or "single").strip().lower()
        if selection_mode not in ("single", "multi"):
            selection_mode = "single"

        min_select = int(fields.get("min_select") or 0)
        max_select = int(fields.get("max_select") or 1)
        if max_select < min_select:
            return None

        name = str(fields.get("name") or "").strip()
        if not name:
            return None

        options_json: list[dict[str, Any]] = []
        for idx, opt in enumerate(options):
            if not isinstance(opt, dict):
                continue
            opt_name = str(opt.get("name") or "").strip()
            if not opt_name:
                continue
            options_json.append(
                {
                    "name": opt_name,
                    "translations": opt.get("translations") or {},
                    "price_delta": float(opt.get("price_delta") or 0),
                    "is_default": bool(opt.get("is_default", False)),
                    "is_available": bool(opt.get("is_available", True)),
                    "sort_order": idx,
                }
            )

        if not options_json:
            return None

        try:
            response = self._client.rpc(
                "create_modifier_group_atomic",
                {
                    "p_restaurant_id": restaurant_id,
                    "p_menu_item_id": attach_to_item_id,
                    "p_name": name,
                    "p_translations": fields.get("translations") or {},
                    "p_selection_mode": selection_mode,
                    "p_min_select": min_select,
                    "p_max_select": max_select,
                    "p_options": options_json,
                },
            ).execute()
            raw = response.data
            if isinstance(raw, str):
                return raw
            if raw is not None:
                return str(raw)
            return None
        except APIError as error:
            logger.warning(
                "create_modifier_group_atomic RPC failed; trying sequential insert (%s)",
                error,
            )
            return self._create_modifier_group_sequential(
                restaurant_id,
                attach_to_item_id,
                name,
                fields.get("translations") or {},
                selection_mode,
                min_select,
                max_select,
                options_json,
            )

    def _create_modifier_group_sequential(
        self,
        restaurant_id: str,
        attach_to_item_id: str,
        name: str,
        translations: dict[str, Any],
        selection_mode: str,
        min_select: int,
        max_select: int,
        options_json: list[dict[str, Any]],
    ) -> str | None:
        """Fallback when RPC migration is not applied yet."""
        group_row = {
            "restaurant_id": restaurant_id,
            "name": name,
            "translations": translations,
            "selection_mode": selection_mode,
            "min_select": min_select,
            "max_select": max_select,
            "sort_order": 0,
        }
        inserted_group = (
            self._client.table("modifier_groups").insert(group_row).execute()
        )
        group = _first(inserted_group.data or [])
        if group is None:
            return None
        group_id = str(group.get("id") or "")
        if not group_id:
            return None

        for opt in options_json:
            opt_row = {
                "modifier_group_id": group_id,
                "name": opt["name"],
                "translations": opt.get("translations") or {},
                "price_delta": opt.get("price_delta", 0),
                "is_default": opt.get("is_default", False),
                "is_available": opt.get("is_available", True),
                "sort_order": int(opt.get("sort_order") or 0),
            }
            self._client.table("modifier_options").insert(opt_row).execute()

        sort_response = (
            self._client.table("menu_item_modifier_groups")
            .select("sort_order")
            .eq("menu_item_id", attach_to_item_id)
            .order("sort_order", desc=True)
            .limit(1)
            .execute()
        )
        top = _first(sort_response.data or [])
        next_sort = _next_sort_order(top)

        link = (
            self._client.table("menu_item_modifier_groups")
            .insert(
                {
                    "menu_item_id": attach_to_item_id,
                    "modifier_group_id": group_id,
                    "sort_order": next_sort,
                }
            )
            .execute()
        )
        if not link.data:
            return None
        return group_id

    def _attach_modifier_group_sync(
        self,
        menu_item_id: str,
        modifier_group_id: str,
        restaurant_id: str,
    ) -> bool:
        if self._menu_item_restaurant_id(menu_item_id) != restaurant_id:
            return False
        group = (
            self._client.table("modifier_groups")
            .select("id")
            .eq("id", modifier_group_id)
            .eq("restaurant_id", restaurant_id)
            .limit(1)
            .execute()
        )
        if _first(group.data or []) is None:
            return False

        existing = (
            self._client.table("menu_item_modifier_groups")
            .select("id")
            .eq("menu_item_id", menu_item_id)
            .eq("modifier_group_id", modifier_group_id)
            .limit(1)
            .execute()
        )
        if _first(existing.data or []) is not None:
            return False

        sort_response = (
            self._client.table("menu_item_modifier_groups")
            .select("sort_order")
            .eq("menu_item_id", menu_item_id)
            .order("sort_order", desc=True)
            .limit(1)
            .execute()
        )
        top = _first(sort_response.data or [])
        next_sort = _next_sort_order(top)

        inserted = (
            self._client.table("menu_item_modifier_groups")
            .insert(
                {
                    "menu_item_id": menu_item_id,
                    "modifier_group_id": modifier_group_id,
                    "sort_order": next_sort,
                }
            )
            .execute()
        )
        return bool(inserted.data)

    def _detach_modifier_group_sync(
        self,
        menu_item_id: str,
        modifier_group_id: str,
        restaurant_id: str,
    ) -> bool:
        if self._menu_item_restaurant_id(menu_item_id) != restaurant_id:
            return False
        probe = (
            self._client.table("menu_item_modifier_groups")
            .select("id")
            .eq("menu_item_id", menu_item_id)
            .eq("modifier_group_id", modifier_group_id)
            .limit(1)
            .execute()
        )
        if _first(probe.data or []) is None:
            return False

        self._client.table("menu_item_modifier_groups").delete().eq(
            "menu_item_id",
            menu_item_id,
        ).eq("modifier_group_id", modifier_group_id).execute()
        return True

    def _update_modifier_group_sync(
        self,
        group_id: str,
        restaurant_id: str,
        fields: dict[str, Any],
    ) -> bool:
        probe = (
            self._client.table("modifier_groups")
            .select("id")
            .eq("id", group_id)
            .eq("restaurant_id", restaurant_id)
            .limit(1)
            .execute()
        )
        if _first(probe.data or []) is None:
            return False

        selection_mode = str(fields.get("selection_mode") or "single").strip().lower()
        if selection_mode not in ("single", "multi"):
            selection_mode = "single"

        min_select = int(fields.get("min_select") or 0)
        max_select = int(fields.get("max_select") or 1)
        if max_select < min_select:
            return False

        name = str(fields.get("name") or "").strip()
        if not name:
            return False

        patch = {
            "name": name,
            "translations": fields.get("translations") or {},
            "selection_mode": selection_mode,
            "min_select": min_select,
            "max_select": max_select,
        }
        self._client.table("modifier_groups").update(patch).eq("id", group_id).eq(
            "restaurant_id",
            restaurant_id,
        ).execute()

        options = fields.get("options") or []
        if not isinstance(options, list):
            return True

        existing_resp = (
            self._client.table("modifier_options")
            .select("id")
            .eq("modifier_group_id", group_id)
            .execute()
        )
        existing_ids = {
            str(row.get("id"))
            for row in (existing_resp.data or [])
            if row.get("id")
        }
        kept_ids: set[str] = set()

        for idx, opt in enumerate(options):
            if not isinstance(opt, dict):
                continue
            opt_name = str(opt.get("name") or "").strip()
            if not opt_name:
                continue
            row = {
                "name": opt_name,
                "translations": opt.get("translations") or {},
                "price_delta": float(opt.get("price_delta") or 0),
                "is_default": bool(opt.get("is_default", False)),
                "is_available": bool(opt.get("is_available", True)),
                "sort_order": idx,
            }
            opt_id = opt.get("id")
            if isinstance(opt_id, str) and opt_id.strip():
                oid = opt_id.strip()
                if oid not in existing_ids:
                    continue
                kept_ids.add(oid)
                self._client.table("modifier_options").update(row).eq("id", oid).eq(
                    "modifier_group_id",
                    group_id,
                ).execute()
            else:
                row["modifier_group_id"] = group_id
                self._client.table("modifier_options").insert(row).execute()

        for orphan_id in existing_ids - kept_ids:
            self._client.table("modifier_options").delete().eq("id", orphan_id).eq(
                "modifier_group_id",
                group_id,
            ).execute()

        return True

    def _delete_modifier_group_sync(self, group_id: str, restaurant_id: str) -> str | None:
        probe = (
            self._client.table("modifier_groups")
            .select("id")
            .eq("id", group_id)
            .eq("restaurant_id", restaurant_id)
            .limit(1)
            .execute()
        )
        if _first(probe.data or []) is None:
            return "not_found"

        counts = self._modifier_attachment_counts(restaurant_id)
        if counts.get(group_id, 0) > 0:
            return "attached"

        self._client.table("modifier_groups").delete().eq("id", group_id).eq(
            "restaurant_id",
            restaurant_id,
        ).execute()
        return None
