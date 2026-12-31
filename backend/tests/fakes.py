"""In-memory stand-in for the supabase-py client.

Supports only what the app's tenant-sensitive code paths use: table().select/
insert/update/delete with eq/in_/order/limit, plus auth.get_user. Nested
PostgREST embeds in select() strings are ignored (rows are returned flat), so
tests that need the nested diner payload build it explicitly.
"""

from __future__ import annotations

import copy
import itertools
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from postgrest.exceptions import APIError


_TIMESTAMPED = {"usage_events", "onboarding_drafts"}


class _Result:
    def __init__(self, data: Any) -> None:
        self.data = data
        self.count = len(data) if isinstance(data, list) else None


def RpcError(message: str) -> APIError:  # noqa: N802
    """The error supabase-py raises when a stored procedure raises `message`."""
    return APIError({"message": message, "code": "P0001", "hint": None, "details": None})


class _Query:
    def __init__(self, db: "FakeSupabase", table: str) -> None:
        self._db = db
        self._table = table
        self._op = "select"
        self._payload: Any = None
        self._filters: list[tuple[str, str, Any]] = []
        self._order: tuple[str, bool] | None = None
        self._limit: int | None = None

    def select(self, *_a: Any, **_k: Any) -> "_Query":
        self._op = "select"
        return self

    def insert(self, payload: Any) -> "_Query":
        self._op, self._payload = "insert", payload
        return self

    def update(self, payload: dict[str, Any]) -> "_Query":
        self._op, self._payload = "update", payload
        return self

    def delete(self) -> "_Query":
        self._op = "delete"
        return self

    def eq(self, col: str, val: Any) -> "_Query":
        self._filters.append(("eq", col, val))
        return self

    def neq(self, col: str, val: Any) -> "_Query":
        self._filters.append(("neq", col, val))
        return self

    def is_(self, col: str, val: Any) -> "_Query":
        self._filters.append(("eq", col, None if val == "null" else val))
        return self

    def in_(self, col: str, vals: list[Any]) -> "_Query":
        self._filters.append(("in", col, list(vals)))
        return self

    def order(self, col: str, desc: bool = False, **_k: Any) -> "_Query":
        self._order = (col, desc)
        return self

    def limit(self, n: int) -> "_Query":
        self._limit = n
        return self

    def gte(self, col: str, val: Any) -> "_Query":
        self._filters.append(("gte", col, val))
        return self

    def lte(self, col: str, val: Any) -> "_Query":
        self._filters.append(("lte", col, val))
        return self

    def _match(self, row: dict[str, Any]) -> bool:
        for kind, col, val in self._filters:
            if "." in col:  # embedded-resource filter: not modelled
                continue
            if kind == "eq" and row.get(col) != val:
                return False
            if kind == "neq" and row.get(col) == val:
                return False
            if kind == "in" and row.get(col) not in val:
                return False
            if kind == "gte" and not (row.get(col) is not None and str(row.get(col)) >= str(val)):
                return False
            if kind == "lte" and not (row.get(col) is not None and str(row.get(col)) <= str(val)):
                return False
        return True

    def execute(self) -> _Result:
        rows = self._db.tables.setdefault(self._table, [])
        if self._op == "insert":
            items = self._payload if isinstance(self._payload, list) else [self._payload]
            out = []
            for item in items:
                row = copy.deepcopy(item)
                row.setdefault("id", self._db.new_id(self._table))
                if self._table in _TIMESTAMPED:
                    row.setdefault("created_at", datetime.now(UTC).isoformat())
                rows.append(row)
                out.append(copy.deepcopy(row))
            return _Result(out)

        matched = [r for r in rows if self._match(r)]
        if self._op == "update":
            for r in matched:
                r.update(copy.deepcopy(self._payload))
            return _Result(copy.deepcopy(matched))
        if self._op == "delete":
            self._db.tables[self._table] = [r for r in rows if r not in matched]
            return _Result(copy.deepcopy(matched))

        if self._order:
            col, desc = self._order
            matched.sort(key=lambda r: (r.get(col) is None, r.get(col)), reverse=desc)
        if self._limit is not None:
            matched = matched[: self._limit]
        return _Result(copy.deepcopy(matched))


class _Auth:
    def __init__(self, db: "FakeSupabase") -> None:
        self._db = db

    def get_user(self, token: str) -> Any:
        user_id = self._db.tokens.get(token)
        if user_id is None:
            raise RuntimeError("invalid JWT")
        return SimpleNamespace(user=SimpleNamespace(id=user_id, factors=self._db.factors.get(user_id, [])))


class _AuthAdmin:
    def __init__(self) -> None:
        self.users: list[SimpleNamespace] = []

    def list_users(self, page: int = 1, per_page: int = 200) -> list[SimpleNamespace]:
        return self.users[(page - 1) * per_page : page * per_page]

    def create_user(self, attrs: dict[str, Any]) -> SimpleNamespace:
        user = SimpleNamespace(id=str(uuid.uuid4()), email=attrs["email"])
        self.users.append(user)
        return SimpleNamespace(user=user)

    def get_user_by_id(self, user_id: str) -> SimpleNamespace:
        return SimpleNamespace(user=next((u for u in self.users if u.id == user_id), None))


class FakeSupabase:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {}
        self.tokens: dict[str, str] = {}
        self.factors: dict[str, list[Any]] = {}
        self.auth = _Auth(self)
        self.auth.admin = _AuthAdmin()  # type: ignore[attr-defined]
        self.rpc_calls: list[tuple[str, Any]] = []
        self.menu_stats: dict[str, Any] = {}
        self.platform_stats: dict[str, Any] = {}
        self._ids = itertools.count(1)

    def new_id(self, table: str) -> str:
        return f"{table}-gen-{next(self._ids)}"

    def rpc(self, name: str, params: dict[str, Any] | None = None) -> Any:
        """Stored procedures are not modelled except create_restaurant_for_owner (a
        simplified copy; the real one is tested in supabase/tests/rls.sql)."""
        self.rpc_calls.append((name, params))
        if name == "menu_stats":  # the SQL is tested in supabase/tests/rls.sql
            return SimpleNamespace(execute=lambda: _Result(self.menu_stats))
        if name == "platform_stats":
            return SimpleNamespace(execute=lambda: _Result(self.platform_stats))
        if name == "create_order":
            return SimpleNamespace(execute=lambda: _Result(self._create_order(**(params or {}))))
        if name == "set_order_status":
            return SimpleNamespace(execute=lambda: _Result(self._set_order_status(**(params or {}))))
        if name == "create_restaurant_for_owner":
            return SimpleNamespace(execute=lambda: _Result(self._create_restaurant(**(params or {}))))
        if name == "create_menu":
            return SimpleNamespace(execute=lambda: _Result(self._create_menu(**(params or {}))))
        if name == "create_menu_with_content":
            return SimpleNamespace(execute=lambda: _Result(self._create_menu_with_content(**(params or {}))))
        if name == "duplicate_menu":
            return SimpleNamespace(execute=lambda: _Result(self._duplicate_menu(**(params or {}))))
        if name == "set_default_menu":
            return SimpleNamespace(execute=lambda: _Result(self._set_default(**(params or {}))))
        if name == "set_item_variants":
            return SimpleNamespace(execute=lambda: _Result(self._set_item_variants(**(params or {}))))
        return SimpleNamespace(execute=lambda: _Result(None))

    # Simplified copies of 20260624120000_orders_functions.sql.
    def _create_order(self, p_restaurant_id: str, p_order: dict[str, Any], p_lines: list[Any]) -> dict[str, Any]:
        orders = [o for o in self.tables.get("orders", []) if o.get("restaurant_id") == p_restaurant_id]
        row = next((o for o in orders if o.get("idempotency_key") == p_order["idempotency_key"]), None)
        duplicate = row is not None
        if row is None:
            number = len(orders) + 1
            now = datetime.now(UTC).isoformat()
            row = self.add(
                "orders", id=str(uuid.uuid4()), restaurant_id=p_restaurant_id, display_number=number,
                public_token=str(uuid.uuid4()), created_at=now, updated_at=now, **copy.deepcopy(p_order),
            )
            if row.get("table_number") is not None:  # the trigger in 20260629120000_table_sessions.sql
                sessions = self.tables.setdefault("table_sessions", [])
                key = (p_restaurant_id, row["table_number"])
                session = next(
                    (s for s in sessions if (s["restaurant_id"], s["table_number"]) == key
                     and s.get("closed_at") is None),
                    None,
                ) or self.add(
                    "table_sessions", id=str(uuid.uuid4()), restaurant_id=p_restaurant_id,
                    table_number=row["table_number"], opened_at=now, closed_at=None,
                )
                row["table_session_id"] = session["id"]
            for line in p_lines:
                self.add("order_lines", id=self.new_id("order_lines"), order_id=row["id"], **copy.deepcopy(line))
        return {**{k: row[k] for k in ("id", "display_number", "public_token", "status", "total")},
                "duplicate": duplicate}

    def _set_order_status(self, p_restaurant_id: str, p_order_id: str, p_status: str, p_actor: str) -> None:
        row = next(
            (o for o in self.tables.get("orders", [])
             if o["id"] == p_order_id and o["restaurant_id"] == p_restaurant_id),
            None,
        )
        if row is None:
            raise RpcError("order_not_found")
        allowed = {"new": {"in_progress", "completed", "cancelled"}, "in_progress": {"completed", "cancelled"},
                   "completed": {"in_progress"}}
        if row["status"] != p_status:
            if p_status not in allowed.get(row["status"], set()):
                raise RpcError("bad_transition")
            row["status"] = p_status
            row["updated_at"] = datetime.now(UTC).isoformat()

    def _set_item_variants(
        self, p_restaurant_id: str, p_item_id: str, p_sizes: list[dict[str, Any]], p_price: Any
    ) -> bool:
        """Simplified copy of set_item_variants (20260630120000_item_sizes.sql)."""
        item = next((i for i in self.tables.get("menu_items", [])
                     if i["id"] == p_item_id and i.get("restaurant_id") == p_restaurant_id), None)
        if item is None:
            return False
        sizes = p_sizes or [{"name": "Regular", "price": p_price or 0}]
        self.tables["item_variants"] = [
            v for v in self.tables.get("item_variants", []) if v["menu_item_id"] != p_item_id
        ]
        for size in sizes:
            self.add("item_variants", id=size.get("id") or self.new_id("item_variants"), menu_item_id=p_item_id,
                     name=size["name"], price=size["price"], translations=size.get("translations") or {})
        item["base_price"] = min(size["price"] for size in sizes)
        return True

    # Simplified copies of the SQL functions in 20260616120000_multi_menu_functions.sql
    # (the real ones are tested in supabase/tests/rls.sql).
    def _create_menu(self, p_restaurant_id: str, p_spec: dict[str, Any], p_max_menus: int) -> str:
        menus = [m for m in self.tables.get("menus", []) if m.get("restaurant_id") == p_restaurant_id]
        if len(menus) >= p_max_menus:
            raise RpcError("menu_limit")
        if any(m.get("slug") == p_spec.get("slug") for m in menus):
            raise RpcError("slug_taken")
        mid = self.new_id("menus")
        self.add(
            "menus", id=mid, restaurant_id=p_restaurant_id, name=p_spec["name"], slug=p_spec["slug"],
            translations=p_spec.get("translations") or {}, kind=p_spec.get("kind") or "rotation",
            schedule=p_spec.get("schedule"), is_active=p_spec.get("is_active", True),
            sort_order=len(menus), is_default=not menus,
        )
        return mid

    def _create_menu_with_content(
        self, p_restaurant_id: str, p_menu_spec: dict[str, Any], p_content: dict[str, Any], p_max_menus: int
    ) -> dict[str, Any]:
        mid = self._create_menu(p_restaurant_id, p_menu_spec, p_max_menus)
        # menus added later are never the default
        for m in self.tables["menus"]:
            if m["id"] == mid:
                m["is_default"] = False
        cats = items = 0
        for category in p_content.get("categories") or []:
            cid = self.new_id("categories")
            self.add("categories", id=cid, menu_id=mid, name=category.get("name_he"))
            cats += 1
            for item in category.get("items") or []:
                self.add("menu_items", id=self.new_id("menu_items"), menu_id=mid, category_id=cid,
                         restaurant_id=p_restaurant_id, name=item.get("name_he"))
                items += 1
        return {"menu_id": mid, "categories_imported": cats, "items_imported": items}

    def _duplicate_menu(self, p_menu_id: str, p_spec: dict[str, Any], p_max_menus: int) -> str:
        src = next((m for m in self.tables.get("menus", []) if m["id"] == p_menu_id), None)
        if src is None:
            raise RpcError("menu_not_found")
        new_id = self._create_menu(
            src["restaurant_id"],
            {**p_spec, "kind": src.get("kind"), "schedule": src.get("schedule"),
             "is_active": p_spec.get("is_active", False)},
            p_max_menus,
        )
        for m in self.tables["menus"]:
            if m["id"] == new_id:
                m["is_default"] = False
        return new_id

    def _set_default(self, p_restaurant_id: str, p_menu_id: str) -> None:
        menus = [m for m in self.tables.get("menus", []) if m.get("restaurant_id") == p_restaurant_id]
        target = next((m for m in menus if m["id"] == p_menu_id), None)
        if target is None:
            raise RpcError("menu_not_found")
        if target.get("kind") == "parallel" or not target.get("is_active"):
            raise RpcError("invalid_default")
        for m in menus:
            m["is_default"] = m["id"] == p_menu_id

    def _create_restaurant(
        self, p_owner_id: str | None, p_spec: dict[str, Any], p_enforce_limit: bool = True
    ) -> dict[str, Any]:
        slug = str(p_spec.get("restaurant_slug") or "").strip().lower()
        name = str(p_spec.get("restaurant_name") or "").strip()
        if not slug or not name:
            raise RpcError("invalid_spec")
        if p_owner_id and p_enforce_limit:
            prof = next((p for p in self.tables.get("profiles", []) if p.get("id") == p_owner_id), {})
            owned = [
                m for m in self.tables.get("restaurant_members", [])
                if m.get("user_id") == p_owner_id and m.get("role", "owner") == "owner"
            ]
            if len(owned) >= int(prof.get("max_restaurants", 2)):
                raise RpcError("restaurant_limit")
        if any(str(r.get("slug", "")).lower() == slug for r in self.tables.get("restaurants", [])):
            raise RpcError("slug_taken")
        rid = self.new_id("restaurants")
        self.add("restaurants", id=rid, name=name, slug=slug, is_active=True,
                 settings={"default_locale": p_spec.get("default_locale") or "he",
                           "currency": p_spec.get("currency") or "ILS"},
                 created_by=p_owner_id)
        mid = self.new_id("menus")
        self.add("menus", id=mid, restaurant_id=rid, name="Main Menu", slug="main-menu", is_active=True)
        cats = items = 0
        for ci, cat in enumerate(p_spec.get("categories") or []):
            if not str(cat.get("name_he") or "").strip():
                continue
            cid = self.new_id("categories")
            self.add("categories", id=cid, menu_id=mid, name=cat["name_he"].strip(), sort_order=ci,
                     translations={"en": {"name": cat.get("name_en") or ""}})
            cats += 1
            for ii, item in enumerate(cat.get("items") or []):
                if not str(item.get("name_he") or "").strip():
                    continue
                iid = self.new_id("menu_items")
                price = max(float(item.get("base_price") or 0), 0)
                self.add("menu_items", id=iid, restaurant_id=rid, menu_id=mid, category_id=cid,
                         name=item["name_he"].strip(), base_price=price, sort_order=ii,
                         translations={"en": {"name": item.get("name_en") or ""}})
                self.add("item_variants", id=self.new_id("item_variants"), menu_item_id=iid,
                         name="Regular", price=price)
                items += 1
        if p_owner_id:
            self.add("restaurant_members", id=self.new_id("restaurant_members"),
                     restaurant_id=rid, user_id=p_owner_id, role="owner")
        self.add("subscriptions", id=self.new_id("subscriptions"), restaurant_id=rid,
                 plan_tier=p_spec.get("plan_tier") or "free", status=p_spec.get("status") or "active")
        return {"restaurant_id": rid, "menu_id": mid, "restaurant_slug": slug,
                "restaurant_name": name, "categories_imported": cats, "items_imported": items}

    def table(self, name: str) -> _Query:
        return _Query(self, name)

    def add(self, table: str, **row: Any) -> dict[str, Any]:
        self.tables.setdefault(table, []).append(row)
        return row

    def snapshot(self, restaurant_id: str) -> dict[str, Any]:
        """Everything that belongs to a restaurant, for before/after comparison."""
        menu_ids = {
            m["id"] for m in self.tables.get("menus", []) if m.get("restaurant_id") == restaurant_id
        }
        cat_ids = {
            c["id"] for c in self.tables.get("categories", []) if c.get("menu_id") in menu_ids
        }
        snap: dict[str, Any] = {}
        for name, rows in self.tables.items():
            kept = [
                r
                for r in rows
                if r.get("restaurant_id") == restaurant_id
                or r.get("menu_id") in menu_ids
                or r.get("category_id") in cat_ids
                or r.get("id") in menu_ids | cat_ids | {restaurant_id}
            ]
            if kept:
                snap[name] = sorted(copy.deepcopy(kept), key=lambda r: str(r.get("id")))
        return snap
