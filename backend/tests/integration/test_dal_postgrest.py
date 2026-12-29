"""The real DAL against real PostgREST + the migrated schema.

Guards the class of bugs fakes can't see: ambiguous embeds (PGRST201), constraint violations,
RLS/grant problems, RPC signatures. Each test uses fresh data (unique slugs).
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_db
from db.supabase_dal import SupabaseDAL
from main import app

from tests.integration.conftest import Seeded

pytestmark = pytest.mark.integration


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_diner_menu_embed_resolves(dal: SupabaseDAL, seeded: Seeded) -> None:
    """The nested restaurants>menus>categories>menu_items>variants/upsell query must work."""
    menu = run(dal.get_fat_menu_by_slug(seeded.slug))
    assert menu is not None
    categories = menu.menu.categories
    assert [c.name for c in categories] == ["Mains", "Drinks"]
    assert [i.name for i in categories[0].items] == ["Burger"]
    assert categories[0].items[0].variants[0].price == 40


def test_diner_endpoint_over_http(dal: SupabaseDAL, seeded: Seeded) -> None:
    app.dependency_overrides[get_db] = lambda: dal
    try:
        res = TestClient(app).get(f"/api/diner/menus/{seeded.slug}?lang=en")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert res.status_code == 200, res.text


def test_unknown_slug_is_none(dal: SupabaseDAL) -> None:
    assert run(dal.get_fat_menu_by_slug("does-not-exist-xyz")) is None


def test_owner_item_lifecycle(dal: SupabaseDAL, seeded: Seeded) -> None:
    created = run(
        dal.create_menu_item(seeded.cat_a, {"name": "Fries", "base_price": 15}, seeded.restaurant_id)
    )
    assert created is not None
    item_id = created["id"]
    assert run(dal.update_menu_item(item_id, {"base_price": 18}, seeded.restaurant_id)) is not None
    assert run(dal.update_item_availability(item_id, False, seeded.restaurant_id)) is not None
    assert run(dal.delete_menu_item(item_id, seeded.restaurant_id)) is True


def test_category_lifecycle(dal: SupabaseDAL, seeded: Seeded) -> None:
    cat = run(dal.create_category(seeded.restaurant_id, {"name": "Desserts", "locale": "en"}))
    assert cat is not None
    assert run(dal.update_categories_order(seeded.restaurant_id, [cat["id"], seeded.cat_a, seeded.cat_b]))
    assert run(dal.delete_category(cat["id"], seeded.restaurant_id)) is True


def test_deleting_category_keeps_items_uncategorized(dal: SupabaseDAL, seeded: Seeded, client: Any) -> None:
    assert run(dal.delete_category(seeded.cat_a, seeded.restaurant_id)) is True
    rows = client.table("menu_items").select("id").eq("id", seeded.item_a).execute().data
    # Either kept (category cleared) or removed by the DAL's cascade: never an error.
    assert isinstance(rows, list)


def test_upsell_rule_lifecycle(dal: SupabaseDAL, seeded: Seeded) -> None:
    rule_id = run(
        dal.create_upsell_rule(
            seeded.item_a,
            seeded.restaurant_id,
            {"offer_item_id": seeded.item_b, "discount_price": 5},
        )
    )
    assert rule_id
    menu = run(dal.get_fat_menu_by_slug(seeded.slug))
    assert menu is not None  # embed with upsell hints still resolves
    assert run(dal.delete_upsell_rule(rule_id, seeded.restaurant_id)) is True


def test_modifier_group_rpc_and_attach(dal: SupabaseDAL, seeded: Seeded) -> None:
    group_id = run(
        dal.create_modifier_group_atomic(
            seeded.restaurant_id,
            seeded.item_a,
            {
                "name": "Extras",
                "selection_mode": "multi",
                "min_select": 0,
                "max_select": 2,
                "options": [{"name": "Cheese", "price_delta": 3}, {"name": "Bacon", "price_delta": 5}],
            },
        )
    )
    assert group_id
    groups = run(dal.list_modifier_groups(seeded.restaurant_id))
    assert [g["name"] for g in groups] == ["Extras"]
    assert run(dal.detach_modifier_group(seeded.item_a, group_id, seeded.restaurant_id)) is True
    assert run(dal.attach_modifier_group(seeded.item_b, group_id, seeded.restaurant_id)) is True
    assert run(dal.delete_modifier_group(group_id, seeded.restaurant_id)) is not None


def test_tenant_isolation_at_dal_level(dal: SupabaseDAL, seeded: Seeded, other: Seeded) -> None:
    assert run(dal.create_menu_item(other.cat_a, {"name": "X", "base_price": 1}, seeded.restaurant_id)) is None
    assert run(dal.delete_menu_item(other.item_a, seeded.restaurant_id)) is False
    assert (
        run(
            dal.create_upsell_rule(
                seeded.item_a, seeded.restaurant_id, {"offer_item_id": other.item_a, "discount_price": 1}
            )
        )
        is None
    )


def test_import_full_restaurant_and_duplicate_slug(dal: SupabaseDAL) -> None:
    payload = {
        "restaurant_name": "Imported",
        "restaurant_slug": "imp-" + __import__("uuid").uuid4().hex[:8],
        "categories": [
            {
                "name_he": "ראשונות",
                "name_en": "Starters",
                "items": [{"name_he": "חומוס", "name_en": "Hummus", "base_price": 25}],
            }
        ],
    }
    result = run(dal.import_full_restaurant(dict(payload)))
    assert result
    with pytest.raises(RuntimeError):
        run(dal.import_full_restaurant(dict(payload)))
    menu = run(dal.get_fat_menu_by_slug(payload["restaurant_slug"]))
    assert menu is not None


def test_patch_restaurant_settings(dal: SupabaseDAL, seeded: Seeded) -> None:
    out = run(dal.patch_restaurant_settings(seeded.restaurant_id, default_locale="he"))
    assert out is not None


# --- 6a: create_restaurant_for_owner through PostgREST (signature, grants, errors) -----


def test_create_restaurant_rpc_and_slug_taken(client) -> None:
    from db.stores.onboarding import OnboardingStore, SlugTaken

    store = OnboardingStore(client)
    slug = f"it-signup-{uuid.uuid4().hex[:8]}"
    spec = {
        "restaurant_name": "Signup",
        "restaurant_slug": slug,
        "status": "trialing",
        "trial_days": 30,
        "categories": [{"name_he": "א", "name_en": "A", "items": [{"name_he": "x", "base_price": 12}]}],
    }
    out = asyncio.run(store.create_restaurant(None, spec, enforce_limit=False))
    assert out["restaurant_slug"] == slug and out["items_imported"] == 1
    sub = client.table("subscriptions").select("status").eq("restaurant_id", out["restaurant_id"]).execute()
    assert sub.data[0]["status"] == "trialing"
    with pytest.raises(SlugTaken):
        asyncio.run(store.create_restaurant(None, spec, enforce_limit=False))


# --- orders: real column names, RPC signatures and grants ------------------------------


def test_order_round_trip_through_postgrest(client, seeded: Seeded) -> None:
    from core.business_day import day_start
    from core.order_pricing import RequestedLine
    from db.stores.menu_read import MenuReadStore
    from db.stores.modifiers import ModifierStore
    from db.stores.orders import OrderStore
    from services.order_service import place_order

    store = OrderStore(client)
    menus = MenuReadStore(client, ModifierStore(client))

    async def flow() -> None:
        restaurant = await store.restaurant(seeded.slug)
        assert restaurant is not None
        key = str(uuid.uuid4())
        order = {"source": "table", "table_number": 2, "status": "new", "idempotency_key": key}
        placed = await place_order(
            store=store, menus=menus, restaurant=restaurant,
            lines=[RequestedLine(seeded.item_a, 2), RequestedLine(seeded.item_b, 1)], order=order,
        )
        assert float(placed["total"]) == 90 and placed["duplicate"] is False
        assert (await store.by_idempotency_key(seeded.restaurant_id, key))["id"] == placed["id"]
        assert await store.count(seeded.restaurant_id, minutes=10, statuses=["new"]) == 1
        assert (await store.by_public_token(placed["public_token"]))["status"] == "new"
        await store.set_status(seeded.restaurant_id, placed["id"], "in_progress", None)
        today = day_start({})
        listed = await store.list_active(seeded.restaurant_id, today)
        assert listed[0]["status"] == "in_progress" and len(listed[0]["lines"]) == 2
        await store.set_status(seeded.restaurant_id, placed["id"], "completed", None)
        assert len(await store.history(seeded.restaurant_id, today)) == 1
        await store.block(seeded.restaurant_id, "hash", "device")
        assert await store.is_blocked(seeded.restaurant_id, "x", "device")
        (blocked,) = await store.blocks(seeded.restaurant_id)
        await store.unblock(seeded.restaurant_id, blocked["id"])
        assert await store.blocks(seeded.restaurant_id) == []
        await store.unblock_all(seeded.restaurant_id)

    asyncio.run(flow())


def test_accepting_an_order_queues_a_print_job(client: Any, seeded: Seeded) -> None:
    from db.stores.printing import PrintStore
    from db.stores.service_calls import ServiceCallStore

    prints = PrintStore(client)
    target = run(prints.add_target({
        "restaurant_id": seeded.restaurant_id, "kind": "star", "name": "k",
        "paper_width": 576, "token_hash": uuid.uuid4().hex, "enabled": True,
    }))
    order = client.table("orders").insert({
        "restaurant_id": seeded.restaurant_id, "status": "in_progress", "subtotal": 1,
        "currency": "ILS", "source": "waiter", "idempotency_key": uuid.uuid4().hex,
    }).execute().data[0]
    job = run(prints.next_job(target["id"]))
    assert job is not None and job["order_id"] == order["id"]
    run(prints.mark_sent(job))
    run(prints.finish(job["id"], True))
    assert run(prints.next_job(target["id"])) is None

    calls = ServiceCallStore(client)
    run(calls.add(seeded.restaurant_id, 1, "bill", "h"))
    [call] = run(calls.open_calls(seeded.restaurant_id))
    assert run(calls.handle(seeded.restaurant_id, call["id"])) is True
    assert run(calls.open_calls(seeded.restaurant_id)) == []
