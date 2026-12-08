"""Owner base_price edits must propagate to a lone variant only."""

from typing import Any

from db.supabase_dal import SupabaseDAL


class _Q:
    def __init__(self, db: "_Client", table: str) -> None:
        self.db, self.table = db, table
        self.op, self.payload, self.filters = "select", None, {}

    def select(self, *_a: Any) -> "_Q":
        return self

    def update(self, payload: dict[str, Any]) -> "_Q":
        self.op, self.payload = "update", payload
        return self

    def eq(self, k: str, v: Any) -> "_Q":
        self.filters[k] = v
        return self

    def execute(self) -> Any:
        rows = [
            r for r in self.db.tables[self.table]
            if all(r.get(k) == v for k, v in self.filters.items())
        ]
        if self.op == "update":
            for r in rows:
                r.update(self.payload)
        return type("R", (), {"data": rows})()


class _Client:
    def __init__(self, variants: list[dict[str, Any]]) -> None:
        self.tables = {
            "menu_items": [{"id": "i1", "restaurant_id": "r1", "base_price": 10}],
            "item_variants": variants,
        }

    def table(self, name: str) -> _Q:
        return _Q(self, name)


def _dal(variants: list[dict[str, Any]]) -> tuple[SupabaseDAL, _Client]:
    dal = SupabaseDAL.__new__(SupabaseDAL)
    client = _Client(variants)
    dal._client = client  # type: ignore[attr-defined]
    return dal, client


def test_single_variant_follows_base_price() -> None:
    dal, c = _dal([{"id": "v1", "menu_item_id": "i1", "price": 10}])
    dal._apply_menu_item_patch("i1", {"base_price": 15}, "r1")
    assert c.tables["item_variants"][0]["price"] == 15


def test_multiple_variants_untouched() -> None:
    vs = [
        {"id": "v1", "menu_item_id": "i1", "price": 10},
        {"id": "v2", "menu_item_id": "i1", "price": 20},
    ]
    dal, c = _dal(vs)
    dal._apply_menu_item_patch("i1", {"base_price": 15}, "r1")
    assert [v["price"] for v in c.tables["item_variants"]] == [10, 20]


def test_no_variants_ok() -> None:
    dal, c = _dal([])
    dal._apply_menu_item_patch("i1", {"base_price": 15}, "r1")
    assert c.tables["menu_items"][0]["base_price"] == 15


def test_non_price_patch_skips_sync() -> None:
    dal, c = _dal([{"id": "v1", "menu_item_id": "i1", "price": 10}])
    dal._apply_menu_item_patch("i1", {"is_available": False}, "r1")
    assert c.tables["item_variants"][0]["price"] == 10
