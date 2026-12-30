"""Orders: reading what is being ordered, writing orders, and the owner's list."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from core.order_pricing import Catalog
from db.stores.base import Store

ACTIVE_STATUSES = ("new", "in_progress")
_DONE_STATUSES = ("completed", "cancelled")
HISTORY_DAYS = 7
_LINE_COLUMNS = "id,order_id,quantity,unit_price,line_total,name_snapshot,variant_name,modifier_snapshot,notes"
_ORDER_COLUMNS = (
    "id,display_number,source,table_number,guest_label,customer_phone,notes,status,subtotal,"
    "tax_mode,tax_rate,tax_label,tax_amount,total,currency,payment_status,created_at,updated_at,completed_at,served_at"
)


def _since(**delta: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(**delta)).isoformat()


class OrderStore(Store):
    async def restaurant(self, slug: str) -> dict[str, Any] | None:
        return await self._run(self._restaurant_sync, slug)

    def _restaurant_sync(self, slug: str) -> dict[str, Any] | None:
        rows = (
            self._client.table("restaurants")
            .select("id,slug,name,settings,is_active")
            .eq("slug", slug.lower())
            .eq("is_active", True)
            .limit(1)
            .execute()
            .data
        )
        return rows[0] if rows else None

    async def save_preferences(self, restaurant_id: str, patch: dict[str, Any]) -> None:
        """Merge keys (ordering, tax, country) into restaurants.settings; None removes a key."""

        def call() -> None:
            rows = (
                self._client.table("restaurants").select("settings").eq("id", restaurant_id)
                .limit(1).execute().data
            )
            settings = dict((rows[0].get("settings") if rows else None) or {})
            for key, value in patch.items():
                if value is None:
                    settings.pop(key, None)
                else:
                    settings[key] = value
            self._client.table("restaurants").update({"settings": settings}).eq("id", restaurant_id).execute()

        await self._run(call)

    async def settings(self, restaurant_id: str) -> dict[str, Any]:
        def call() -> dict[str, Any]:
            rows = (
                self._client.table("restaurants").select("settings").eq("id", restaurant_id)
                .limit(1).execute().data
            )
            return dict((rows[0].get("settings") if rows else None) or {})

        return await self._run(call)

    # -- catalog ------------------------------------------------------------------------

    async def catalog(self, restaurant_id: str, item_ids: list[str], menu_ids: set[str]) -> Catalog:
        """Rows needed to price `item_ids`; only visible, available dishes of the given menus."""
        return await self._run(self._catalog_sync, restaurant_id, item_ids, menu_ids)

    def _rows(self, table: str, columns: str, column: str, values: list[str]) -> list[dict[str, Any]]:
        if not values:
            return []
        return self._client.table(table).select(columns).in_(column, values).execute().data or []

    def _catalog_sync(self, restaurant_id: str, item_ids: list[str], menu_ids: set[str]) -> Catalog:
        items = (
            self._client.table("menu_items")
            .select("id,menu_id,category_id,name,translations,base_price,is_available,is_visible")
            .eq("restaurant_id", restaurant_id)
            .in_("id", item_ids)
            .execute()
            .data
            or []
        )
        hidden_categories = {
            str(c["id"])
            for c in self._rows(
                "categories", "id,is_visible", "id",
                [str(i["category_id"]) for i in items if i.get("category_id")],
            )
            if c.get("is_visible") is False
        }
        usable = {
            str(i["id"]): i
            for i in items
            if i.get("is_available") is not False
            and i.get("is_visible") is not False
            and str(i.get("menu_id")) in menu_ids
            and str(i.get("category_id")) not in hidden_categories
        }
        ids = list(usable)

        variants: dict[str, list[dict[str, Any]]] = {}
        for row in self._rows("item_variants", "*", "menu_item_id", ids):
            variants.setdefault(str(row["menu_item_id"]), []).append(row)

        links = self._rows(
            "menu_item_modifier_groups",
            "menu_item_id,modifier_group_id,sort_order,min_select_override,max_select_override",
            "menu_item_id", ids,
        )
        group_ids = list({str(link["modifier_group_id"]) for link in links})
        by_group = {
            str(g["id"]): g
            for g in self._rows(
                "modifier_groups",
                "id,name,translations,selection_mode,min_select,max_select,is_active",
                "id", group_ids,
            )
            if g.get("is_active") is not False
        }
        options: dict[str, list[dict[str, Any]]] = {}
        for row in self._rows(
            "modifier_options",
            "id,modifier_group_id,name,translations,price_delta,is_available,sort_order",
            "modifier_group_id", list(by_group),
        ):
            options.setdefault(str(row["modifier_group_id"]), []).append(row)

        groups: dict[str, list[dict[str, Any]]] = {}
        for link in sorted(links, key=lambda r: r.get("sort_order") or 0):
            group = by_group.get(str(link["modifier_group_id"]))
            if group is None:
                continue
            effective = dict(group)
            for key in ("min_select", "max_select"):
                if link.get(f"{key}_override") is not None:
                    effective[key] = link[f"{key}_override"]
            groups.setdefault(str(link["menu_item_id"]), []).append(effective)

        upsells = self._rows(
            "upsell_rules", "trigger_item_id,offer_item_id,discount_price", "offer_item_id", ids
        )
        for rows in variants.values():  # cheapest first, the default size
            rows.sort(key=lambda v: (float(v.get("price") or 0), str(v.get("name") or "")))
        return Catalog(items=usable, variants=variants, groups=groups, options=options, upsells=upsells)

    # -- writing ------------------------------------------------------------------------

    async def create(self, restaurant_id: str, order: dict[str, Any], lines: list[dict[str, Any]]) -> dict[str, Any]:
        def call() -> Any:
            return self._client.rpc(
                "create_order", {"p_restaurant_id": restaurant_id, "p_order": order, "p_lines": lines}
            ).execute()

        return (await self._run(call)).data

    async def set_status(self, restaurant_id: str, order_id: str, status: str, actor_id: str) -> None:
        def call() -> Any:
            return self._client.rpc(
                "set_order_status",
                {"p_restaurant_id": restaurant_id, "p_order_id": order_id,
                 "p_status": status, "p_actor": actor_id},
            ).execute()

        await self._run(call)

    # -- reading ------------------------------------------------------------------------

    async def by_idempotency_key(self, restaurant_id: str, key: str) -> dict[str, Any] | None:
        return await self._run(self._one_sync, restaurant_id, "idempotency_key", key)

    async def by_public_token(self, token: str) -> dict[str, Any] | None:
        def call() -> dict[str, Any] | None:
            rows = (
                self._client.table("orders")
                .select("display_number,status,total,currency,created_at,public_token")
                .eq("public_token", token)
                .limit(1)
                .execute()
                .data
            )
            return rows[0] if rows else None

        return await self._run(call)

    def _one_sync(self, restaurant_id: str, column: str, value: str) -> dict[str, Any] | None:
        rows = (
            self._client.table("orders")
            .select("id,display_number,public_token,status,source,total,currency,client_ip_hash,device_id")
            .eq("restaurant_id", restaurant_id)
            .eq(column, value)
            .limit(1)
            .execute()
            .data
        )
        return rows[0] if rows else None

    async def get(self, restaurant_id: str, order_id: str) -> dict[str, Any] | None:
        return await self._run(self._one_sync, restaurant_id, "id", order_id)

    async def for_ticket(self, restaurant_id: str, order_id: str) -> dict[str, Any] | None:
        def call() -> dict[str, Any] | None:
            rows = (
                self._client.table("orders").select(_ORDER_COLUMNS)
                .eq("restaurant_id", restaurant_id).eq("id", order_id).limit(1).execute().data
            )
            return self._with_lines(rows)[0] if rows else None

        return await self._run(call)

    async def list_active(self, restaurant_id: str, since: datetime) -> list[dict[str, Any]]:
        """The orders of the working day that began at `since`, oldest first, with lines."""
        return await self._run(self._list_active_sync, restaurant_id, since.isoformat())

    def _list_active_sync(self, restaurant_id: str, since: str) -> list[dict[str, Any]]:
        def query() -> Any:
            return self._client.table("orders").select(_ORDER_COLUMNS).eq("restaurant_id", restaurant_id)

        open_rows = query().in_("status", list(ACTIVE_STATUSES)).gte("created_at", since).limit(200).execute().data or []
        closed = (
            query()
            .in_("status", list(_DONE_STATUSES))
            .gte("created_at", since)
            .order("updated_at", desc=True)
            .limit(100)
            .execute()
            .data
            or []
        )
        return self._with_lines(sorted([*open_rows, *closed], key=lambda o: o["display_number"]))

    async def history(self, restaurant_id: str, today: datetime) -> list[dict[str, Any]]:
        """A week of closed orders, plus ones left unhandled on an earlier day."""
        def call() -> list[dict[str, Any]]:
            rows = (
                self._client.table("orders")
                .select(_ORDER_COLUMNS)
                .eq("restaurant_id", restaurant_id)
                .gte("created_at", _since(days=HISTORY_DAYS))
                .order("created_at", desc=True)
                .limit(300)
                .execute()
                .data
                or []
            )
            rows = [
                r for r in rows
                if r["status"] in _DONE_STATUSES or datetime.fromisoformat(r["created_at"]) < today
            ]
            return self._with_lines(rows)

        return await self._run(call)

    def _with_lines(self, orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
        lines: dict[str, list[dict[str, Any]]] = {}
        for row in self._rows("order_lines", _LINE_COLUMNS, "order_id", [str(o["id"]) for o in orders]):
            lines.setdefault(str(row["order_id"]), []).append(row)
        return [{**o, "lines": lines.get(str(o["id"]), [])} for o in orders]

    # -- spam protection ----------------------------------------------------------------

    def _count(self, restaurant_id: str, filters: dict[str, Any], since: str | None, statuses: list[str]) -> int:
        q = self._client.table("orders").select("id", count="exact").eq("restaurant_id", restaurant_id)
        for column, value in filters.items():
            q = q.eq(column, value)
        if since:
            q = q.gte("created_at", since)
        if statuses:
            q = q.in_("status", statuses)
        resp = q.execute()
        count = getattr(resp, "count", None)
        return int(count) if count is not None else len(resp.data or [])

    async def count(
        self, restaurant_id: str, *, minutes: int | None = None, since: datetime | None = None,
        statuses: list[str] | None = None, **filters: Any,
    ) -> int:
        start = since.isoformat() if since else (_since(minutes=minutes) if minutes else None)
        return await self._run(self._count, restaurant_id, filters, start, statuses or [])

    async def is_blocked(self, restaurant_id: str, ip_hash: str, device_id: str) -> bool:
        def call() -> bool:
            rows = (
                self._client.table("blocked_order_clients")
                .select("ip_hash,device_id")
                .eq("restaurant_id", restaurant_id)
                .execute()
                .data
                or []
            )
            return any(
                (r.get("ip_hash") and r["ip_hash"] == ip_hash)
                or (r.get("device_id") and r["device_id"] == device_id)
                for r in rows
            )

        return await self._run(call)

    async def blocks(self, restaurant_id: str) -> list[dict[str, Any]]:
        """Blocked senders, newest first, each with the latest order that identifies it."""

        def call() -> list[dict[str, Any]]:
            rows = (
                self._client.table("blocked_order_clients")
                .select("id,device_id,created_at")
                .eq("restaurant_id", restaurant_id)
                .order("created_at", desc=True)
                .limit(100)
                .execute()
                .data
                or []
            )
            result = []
            for row in rows:
                orders = []
                if row.get("device_id"):
                    orders = (
                        self._client.table("orders")
                        .select("display_number,guest_label,customer_phone,table_number")
                        .eq("restaurant_id", restaurant_id)
                        .eq("device_id", row["device_id"])
                        .order("created_at", desc=True)
                        .limit(1)
                        .execute()
                        .data
                        or []
                    )
                result.append({"id": row["id"], "created_at": row.get("created_at"),
                               "order": orders[0] if orders else None})
            return result

        return await self._run(call)

    async def unblock(self, restaurant_id: str, block_id: str) -> None:
        def call() -> None:
            (self._client.table("blocked_order_clients").delete()
             .eq("restaurant_id", restaurant_id).eq("id", block_id).execute())

        await self._run(call)

    async def unblock_all(self, restaurant_id: str) -> None:
        def call() -> None:
            self._client.table("blocked_order_clients").delete().eq("restaurant_id", restaurant_id).execute()

        await self._run(call)

    async def delete_orders(self, restaurant_id: str, order_id: str, device_id: str | None) -> None:
        """Erase the order, and every other one from the same phone. Lines and events cascade."""

        def call() -> None:
            query = self._client.table("orders").delete().eq("restaurant_id", restaurant_id)
            (query.eq("device_id", device_id) if device_id else query.eq("id", order_id)).execute()

        await self._run(call)

    async def block(self, restaurant_id: str, ip_hash: str | None, device_id: str | None) -> None:
        def call() -> None:
            self._client.table("blocked_order_clients").insert(
                {"restaurant_id": restaurant_id, "ip_hash": ip_hash, "device_id": device_id}
            ).execute()

        await self._run(call)
