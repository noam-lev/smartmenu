"""Placing and handling orders through the API (pricing, channels, spam limits, tenancy)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from core.order_pricing import Catalog, OrderError, RequestedLine, TaxSettings, apply_tax, price_lines
from db.stores import platform_flags
from core.business_day import day_start
from core.ordering import DEFAULT_REJECT_FROM, parse_ordering_settings
from db.stores.menu_read import MenuReadStore
from services import order_service

from tests.conftest import OWNER_A, OWNER_B

ORDERING = {"channels": {"table": True, "named": True}, "table_count": 10}


@pytest.fixture(autouse=True)
def _setup(fake_db, monkeypatch):
    platform_flags.reset_cache()
    rest = next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")
    rest["settings"] = {"currency": "ILS", "default_locale": "he", "ordering": dict(ORDERING)}
    fake_db.add("subscriptions", id="sub-A", restaurant_id="rest-A", plan_tier="pro", status="active")
    for n in (1, 2):
        fake_db.add("item_variants", id=f"var-A{n}", menu_item_id=f"item-A{n}", name="Regular", price=10 * n)

    async def open_menus(self, slug: str, now: Any = None) -> set[str]:
        return {"menu-A"}

    monkeypatch.setattr(MenuReadStore, "orderable_menu_ids", open_menus)
    monkeypatch.delenv("TURNSTILE_SECRET_KEY", raising=False)


def body(**kw: Any) -> dict[str, Any]:
    return {
        "channel": "table",
        "table_number": 3,
        "lines": [{"item_id": "item-A1", "quantity": 2}],
        "idempotency_key": str(uuid.uuid4()),
        "device_id": str(uuid.uuid4()),
        **kw,
    }


def post(client, data: dict[str, Any], slug: str = "alpha"):
    return client.post(f"/api/diner/orders/{slug}", json=data)


def owner(token: str = OWNER_A) -> dict[str, str]:
    return {"Authorization": f"Bearer tok-{token}"}


def test_prices_come_from_the_database_and_the_owner_sees_the_order(client, fake_db):
    res = post(client, body(notes="no onions"))
    assert res.status_code == 201, res.text
    placed = res.json()
    assert placed["total"] == 20 and placed["status"] == "new" and placed["display_number"] == 1

    orders = client.get("/api/owner/alpha/orders", headers=owner()).json()["orders"]
    assert orders[0]["table_number"] == 3 and orders[0]["lines"][0]["name_snapshot"] == "Dish A1"

    status = client.get(f"/api/diner/order-status/{placed['order_token']}").json()
    assert status == {**status, "display_number": 1, "status": "new", "total": 20.0}


def test_a_client_cannot_send_a_price(client):
    data = body()
    data["lines"][0]["unit_price"] = 0.01
    assert post(client, data).status_code == 422


def test_retry_returns_the_same_order(client, fake_db):
    data = body()
    first, again = post(client, data).json(), post(client, data).json()
    assert first == again and len(fake_db.tables["orders"]) == 1


def test_auto_accept(client, fake_db):
    fake_db.tables["restaurants"][0]["settings"]["ordering"]["auto_accept"] = True
    assert post(client, body()).json()["status"] == "in_progress"


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"table_number": None}, "bad_table"),
        ({"table_number": 11}, "bad_table"),
        ({"channel": "named"}, "name_required"),
        ({"lines": [{"item_id": "item-B1", "quantity": 1}]}, "item_unavailable"),
        ({"lines": [{"item_id": "item-A1", "quantity": 1, "option_ids": ["nope"]}]}, "invalid_options"),
        ({"menu_id": "menu-B"}, "menu_closed"),
    ],
)
def test_refusals(client, overrides, code):
    res = post(client, body(**overrides))
    assert res.status_code == 400 and res.json()["detail"]["code"] == code


def test_unavailable_dish_is_refused(client, fake_db):
    next(i for i in fake_db.tables["menu_items"] if i["id"] == "item-A1")["is_available"] = False
    assert post(client, body()).json()["detail"]["code"] == "item_unavailable"


@pytest.mark.parametrize(("plan", "status"), [("starter", "active"), ("free", "expired")])
def test_plan_is_enforced_on_the_server(client, fake_db, plan, status):
    sub = next(s for s in fake_db.tables["subscriptions"] if s["id"] == "sub-A")
    sub.update(plan_tier=plan, status=status)
    res = post(client, body())
    assert res.status_code == 403 and res.json()["detail"]["code"] == "ordering_off"


def test_channel_must_be_switched_on(client, fake_db):
    fake_db.tables["restaurants"][0]["settings"]["ordering"] = {"channels": {"table": True}}
    assert post(client, body(channel="named", name="Dana")).status_code == 403


def test_one_table_cannot_flood(client):
    for _ in range(DEFAULT_REJECT_FROM - 1):
        assert post(client, body()).status_code == 201
    res = post(client, body())
    assert res.status_code == 429 and res.json()["detail"]["code"] == "table_busy"


def test_owner_chooses_when_a_table_is_turned_away(client, fake_db):
    fake_db.tables["restaurants"][0]["settings"]["ordering"] = {**ORDERING, "table_reject_from": 2}
    assert post(client, body()).status_code == 201
    assert post(client, body()).json()["detail"]["code"] == "table_busy"


def test_waiter_call_needs_tables():
    prefs = parse_ordering_settings({"ordering": {"channels": {"named": True}, "waiter_call": True}})
    assert prefs.waiter_call is False


def test_one_device_cannot_flood(client, monkeypatch):
    monkeypatch.setattr(order_service, "MAX_PER_DEVICE", 1)
    device = str(uuid.uuid4())
    assert post(client, body(device_id=device)).status_code == 201
    assert post(client, body(device_id=device)).json()["detail"]["code"] == "too_many_orders"


def test_restaurant_cap_turns_diners_away_and_tells_the_owner(client, monkeypatch):
    monkeypatch.setattr(order_service, "MAX_WAITING_PER_RESTAURANT", 1)
    monkeypatch.setattr("api.routes.orders.MAX_WAITING_PER_RESTAURANT", 1)
    assert post(client, body()).status_code == 201
    assert post(client, body(table_number=4)).json()["detail"]["code"] == "restaurant_busy"
    assert client.get("/api/owner/alpha/orders", headers=owner()).json()["busy"] is True


def test_status_flow_and_tenancy(client):
    post(client, body())
    order_id = client.get("/api/owner/alpha/orders", headers=owner()).json()["orders"][0]["id"]
    url = f"/api/owner/alpha/orders/{order_id}"
    assert client.patch(url, headers=owner(OWNER_B), json={"status": "completed"}).status_code == 403
    other = f"/api/owner/bravo/orders/{order_id}"
    assert client.patch(other, headers=owner(OWNER_B), json={"status": "completed"}).status_code == 404
    assert client.patch(url, headers=owner(), json={"status": "completed"}).status_code == 200
    assert client.patch(url, headers=owner(), json={"status": "cancelled"}).status_code == 409
    history = client.get("/api/owner/alpha/orders?scope=history", headers=owner()).json()["orders"]
    assert [o["status"] for o in history] == ["completed"]


def test_blocking_a_sender(client):
    device = str(uuid.uuid4())
    post(client, body(channel="named", name="Troll", device_id=device))
    order_id = client.get("/api/owner/alpha/orders", headers=owner()).json()["orders"][0]["id"]
    assert client.post(f"/api/owner/alpha/orders/{order_id}/block", headers=owner()).status_code == 200
    res = post(client, body(channel="named", name="Troll", device_id=device))
    assert res.status_code == 429 and res.json()["detail"]["code"] == "blocked"
    blocks = client.get("/api/owner/alpha/order-blocks", headers=owner()).json()["blocks"]
    assert [b["order"]["guest_label"] for b in blocks] == ["Troll"]
    url = f"/api/owner/alpha/order-blocks/{blocks[0]['id']}"
    assert client.delete(url, headers=owner(OWNER_B)).status_code == 403
    assert client.delete("/api/owner/alpha/order-blocks", headers=owner()).status_code == 204
    assert post(client, body(channel="named", name="Troll", device_id=device)).status_code == 201


def test_captcha_is_required_without_a_table(client, monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "x")
    res = post(client, body(channel="named", name="Dana"))
    assert res.status_code == 400 and res.json()["detail"]["code"] == "verification_failed"
    assert post(client, body()).status_code == 201


# -- pricing ------------------------------------------------------------------------------

CATALOG = Catalog(
    items={"a": {"name": "A", "base_price": 10}, "b": {"name": "B", "base_price": 8}},
    variants={},
    groups={"a": [{"id": "g", "name": "Sauce", "selection_mode": "single", "min_select": 1, "max_select": 1}]},
    options={"g": [{"id": "o", "name": "Hot", "price_delta": 1.5}]},
    upsells=[{"trigger_item_id": "a", "offer_item_id": "b", "discount_price": 5}],
)


def priced(*lines: RequestedLine):
    return price_lines(list(lines), CATALOG, currency="ILS", locale="en")


def test_modifiers_add_to_the_price_and_required_groups_are_required():
    row = priced(RequestedLine("a", 2, option_ids=("o",)))[0]
    assert row["unit_price"] == 11.5 and row["line_total"] == 23
    assert row["modifier_snapshot"][0]["option"] == "Hot"
    with pytest.raises(OrderError):
        priced(RequestedLine("a", 1))


def test_upsell_discount_needs_the_trigger_and_is_capped_by_it():
    assert priced(RequestedLine("b", 1, upsell=True))[0]["unit_price"] == 8
    rows = priced(RequestedLine("a", 1, option_ids=("o",)), RequestedLine("b", 3, upsell=True))
    assert [(r["quantity"], r["unit_price"]) for r in rows[1:]] == [(1, 5.0), (2, 8.0)]


def test_tax_modes():
    assert apply_tax(Decimal("118"), TaxSettings("inclusive", Decimal("18")), "ILS") == (Decimal("18.00"), Decimal("118"))
    assert apply_tax(Decimal("100"), TaxSettings("exclusive", Decimal("7.5")), "USD") == (Decimal("7.50"), Decimal("107.50"))
    assert apply_tax(Decimal("1000"), TaxSettings("exclusive", Decimal("10")), "JPY")[1] == Decimal("1100")


def test_one_captcha_covers_the_browser_for_a_day(client, monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "x")

    async def verify(token, ip, action=None):
        return token == "ok"

    monkeypatch.setattr("api.routes.orders.verify_turnstile", verify)
    device = str(uuid.uuid4())
    named = {"channel": "named", "name": "Dana", "device_id": device}
    first = post(client, body(**named, turnstile_token="ok")).json()["human_pass"]
    assert post(client, body(**named, human_pass=first)).status_code == 201
    other = {**named, "device_id": str(uuid.uuid4())}
    assert post(client, body(**other, human_pass=first)).status_code == 400
    assert post(client, body(**named, human_pass="1." + "0" * 64)).status_code == 400


def test_yesterdays_orders_leave_the_live_screen(client, fake_db):
    post(client, body())
    fake_db.tables["orders"][0]["created_at"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    assert client.get("/api/owner/alpha/orders", headers=owner()).json()["orders"] == []
    history = client.get("/api/owner/alpha/orders?scope=history", headers=owner()).json()["orders"]
    assert [o["status"] for o in history] == ["new"]
    for _ in range(DEFAULT_REJECT_FROM - 1):  # and it no longer counts against the table
        assert post(client, body()).status_code == 201


@pytest.mark.parametrize("now,start", [
    ("2026-12-24T23:30:00+00:00", "2026-12-24T02:00:00+00:00"),  # 01:30 in Israel: still last evening
    ("2026-12-25T02:30:00+00:00", "2026-12-25T02:00:00+00:00"),
])
def test_the_working_day_turns_at_four(now, start):
    assert day_start({}, datetime.fromisoformat(now)).isoformat() == start


def test_blocking_can_erase_everything_that_phone_sent(client):
    troll, guest = str(uuid.uuid4()), str(uuid.uuid4())
    for device, name in ((troll, "Troll"), (troll, "Troll"), (guest, "Dana")):
        post(client, body(channel="named", name=name, device_id=device))
    orders = client.get("/api/owner/alpha/orders", headers=owner()).json()["orders"]
    target = next(o for o in orders if o["guest_label"] == "Troll")
    url = f"/api/owner/alpha/orders/{target['id']}/block?delete_orders=true"
    assert client.post(url, headers=owner(OWNER_B)).status_code == 403
    assert client.post(url, headers=owner()).json() == {"status": "deleted"}
    left = client.get("/api/owner/alpha/orders", headers=owner()).json()["orders"]
    assert [o["guest_label"] for o in left] == ["Dana"]
    res = post(client, body(channel="named", name="Troll", device_id=troll))
    assert res.json()["detail"]["code"] == "blocked"


def test_auto_accepted_orders_are_still_capped_per_table_and_restaurant(client, fake_db, monkeypatch):
    fake_db.tables["restaurants"][0]["settings"]["ordering"]["auto_accept"] = True
    monkeypatch.setattr(order_service, "MAX_PER_TABLE", 3)
    monkeypatch.setattr(order_service, "MAX_TABLE_ORDERS_PER_RESTAURANT", 5)
    for _ in range(3):
        assert post(client, body()).status_code == 201
    assert post(client, body()).json()["detail"]["code"] == "table_busy"
    for table in (4, 5):
        assert post(client, body(table_number=table)).status_code == 201
    assert post(client, body(table_number=6)).json()["detail"]["code"] == "restaurant_busy"
    # Guests without a table are not counted against the tables.
    assert post(client, body(channel="named", name="Dana", table_number=None)).status_code == 201


def test_a_busy_table_is_asked_for_a_captcha_only_when_one_is_configured(client, fake_db, monkeypatch):
    fake_db.tables["restaurants"][0]["settings"]["ordering"]["auto_accept"] = True
    monkeypatch.setattr(order_service, "CAPTCHA_FROM_PER_TABLE", 2)
    for _ in range(4):  # no key: never asked
        assert post(client, body(table_number=1)).status_code == 201

    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "x")

    async def verify(token, ip, action=None):
        return token == "ok"

    monkeypatch.setattr("api.routes.orders.verify_turnstile", verify)
    device = str(uuid.uuid4())
    for _ in range(2):  # a normal table is not asked
        assert post(client, body(table_number=2)).status_code == 201
    assert post(client, body(table_number=2)).json()["detail"]["code"] == "captcha_required"
    assert post(client, body(table_number=2, turnstile_token="bad")).json()["detail"]["code"] == "verification_failed"
    passed = post(client, body(table_number=2, turnstile_token="ok", device_id=device))
    assert passed.status_code == 201
    again = body(table_number=2, device_id=device, human_pass=passed.json()["human_pass"])
    assert post(client, again).status_code == 201
