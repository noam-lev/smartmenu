"""In-memory stand-in for the supabase-py client.

Supports only what the app's tenant-sensitive code paths use: table().select/
insert/update/delete with eq/in_/order/limit, plus auth.get_user. Nested
PostgREST embeds in select() strings are ignored (rows are returned flat), so
tests that need the nested diner payload build it explicitly.
"""

from __future__ import annotations

import copy
import itertools
from types import SimpleNamespace
from typing import Any


class _Result:
    def __init__(self, data: list[dict[str, Any]]) -> None:
        self.data = data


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

    def in_(self, col: str, vals: list[Any]) -> "_Query":
        self._filters.append(("in", col, list(vals)))
        return self

    def order(self, col: str, desc: bool = False, **_k: Any) -> "_Query":
        self._order = (col, desc)
        return self

    def limit(self, n: int) -> "_Query":
        self._limit = n
        return self

    def _match(self, row: dict[str, Any]) -> bool:
        for kind, col, val in self._filters:
            if "." in col:  # embedded-resource filter: not modelled
                continue
            if kind == "eq" and row.get(col) != val:
                return False
            if kind == "in" and row.get(col) not in val:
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
        return SimpleNamespace(user=SimpleNamespace(id=user_id))


class FakeSupabase:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {}
        self.tokens: dict[str, str] = {}
        self.auth = _Auth(self)
        self.rpc_calls: list[tuple[str, Any]] = []
        self._ids = itertools.count(1)

    def new_id(self, table: str) -> str:
        return f"{table}-gen-{next(self._ids)}"

    def rpc(self, name: str, params: dict[str, Any] | None = None) -> Any:
        """Stored procedures are not modelled; calls are recorded and return no data."""
        self.rpc_calls.append((name, params))
        return SimpleNamespace(execute=lambda: _Result(None))  # type: ignore[arg-type]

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
