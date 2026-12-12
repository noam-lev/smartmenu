"""Superadmin onboarding goes through the shared transactional create; rollback helper."""

from __future__ import annotations

import asyncio
import itertools
from typing import Any

import pytest
from fastapi import HTTPException

from api.routes.superadmin_restaurants import OnboardingPayload, onboard_restaurant
from db.cleanup import rollback_restaurant
from db.stores.admin import AdminStore
from tests.fakes import FakeSupabase, RpcError


class _Resp:
    def __init__(self, data: Any) -> None:
        self.data = data


class FakeClient:
    def __init__(self, fail_on: tuple[str, int] | None = None, fail_delete: str | None = None) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {}
        self.fail_on = fail_on  # (table, nth insert to fail, 1-based)
        self.fail_delete = fail_delete
        self.counts: dict[str, int] = {}
        self._ids = itertools.count(1)

    def table(self, name: str) -> "_Q":
        return _Q(self, name)


class _Q:
    def __init__(self, c: FakeClient, name: str) -> None:
        self.c, self.name = c, name
        self.op = "select"
        self.row: dict[str, Any] = {}
        self.filters: list[tuple[str, Any]] = []

    def select(self, *_a: Any) -> "_Q":
        return self

    def insert(self, row: dict[str, Any]) -> "_Q":
        self.op, self.row = "insert", row
        return self

    def delete(self) -> "_Q":
        self.op = "delete"
        return self

    def eq(self, col: str, val: Any) -> "_Q":
        self.filters.append((col, val))
        return self

    def limit(self, _n: int) -> "_Q":
        return self

    def _match(self, r: dict[str, Any]) -> bool:
        return all(r.get(k) == v for k, v in self.filters)

    def execute(self) -> _Resp:
        rows = self.c.tables.setdefault(self.name, [])
        if self.op == "insert":
            n = self.c.counts[self.name] = self.c.counts.get(self.name, 0) + 1
            if self.c.fail_on == (self.name, n):
                raise RuntimeError(f"boom inserting {self.name}")
            row = {"id": f"id{next(self.c._ids)}", **self.row}
            rows.append(row)
            return _Resp([row])
        if self.op == "delete":
            if self.c.fail_delete == self.name:
                raise RuntimeError("delete failed")
            # categories are keyed by menu_id; menu_items by restaurant_id
            self.c.tables[self.name] = [r for r in rows if not self._match(r)]
            return _Resp([])
        return _Resp([r for r in rows if self._match(r)])


def _payload() -> OnboardingPayload:
    return OnboardingPayload(
        restaurant_name="Cafe",
        restaurant_slug="cafe",
        categories=[
            {"name_he": "א", "name_en": "A", "items": [
                {"name_he": "x", "name_en": "x", "base_price": 1},
                {"name_he": "y", "name_en": "y", "base_price": 2},
            ]},
            {"name_he": "ב", "name_en": "B", "items": [{"name_he": "z", "name_en": "z", "base_price": 3}]},
        ],
    )


def _run(client: Any) -> dict[str, Any]:
    return asyncio.run(onboard_restaurant(_payload(), _user_id="u", admin=AdminStore(client)))  # type: ignore[arg-type]


def test_superadmin_onboard_uses_the_shared_transactional_create() -> None:
    db = FakeSupabase()
    out = _run(db)
    assert out["items_imported"] == 3 and out["categories_imported"] == 2
    name, params = db.rpc_calls[-1]
    assert name == "create_restaurant_for_owner"
    assert params["p_enforce_limit"] is False  # superadmin is not limited
    assert params["p_spec"]["status"] == "active"
    assert len(db.tables["item_variants"]) == 3  # every item gets its Regular variant


def test_duplicate_slug_is_409_and_creates_nothing_new() -> None:
    db = FakeSupabase()
    _run(db)
    before = {k: len(v) for k, v in db.tables.items()}
    with pytest.raises(HTTPException) as ei:
        _run(db)
    assert ei.value.status_code == 409
    assert {k: len(v) for k, v in db.tables.items()} == before


def test_db_failure_is_500_with_safe_message() -> None:
    db = FakeSupabase()

    def boom(*_a: Any, **_k: Any) -> Any:
        raise RpcError("insert or update on table violates foreign key")

    db._create_restaurant = boom  # type: ignore[method-assign]
    with pytest.raises(HTTPException) as ei:
        _run(db)
    assert ei.value.status_code == 500
    assert "no data was saved" in ei.value.detail


def test_rollback_reports_failed_steps_and_continues() -> None:
    """rollback_restaurant is still used by RestaurantStore's legacy import path."""
    c = FakeClient()
    c.tables = {
        "restaurants": [{"id": "r1"}],
        "menus": [{"id": "m1", "restaurant_id": "r1"}],
        "menu_items": [{"id": "i1", "restaurant_id": "r1"}],
    }
    c.fail_delete = "menu_items"
    failures = rollback_restaurant(c, "r1")
    assert failures == ["menu_items"]
    assert not c.tables["restaurants"]  # later steps still ran
