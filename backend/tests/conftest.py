from __future__ import annotations

import os

os.environ["ENVIRONMENT"] = "development"  # before importing main (prod validates env vars)

import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_db, get_supabase_client
from db.supabase_dal import SupabaseDAL
from main import app

from tests.fakes import FakeSupabase

# token -> user id; the fake auth backend accepts exactly these.
OWNER_A, OWNER_B, SUPER, STRANGER = "owner-a", "owner-b", "super", "stranger"


def seed(db: FakeSupabase) -> None:
    for tok in (OWNER_A, OWNER_B, SUPER, STRANGER):
        db.tokens[f"tok-{tok}"] = tok
    db.add("profiles", id=SUPER, role="superadmin")
    db.add("profiles", id=OWNER_A, role="owner")
    db.add("profiles", id=OWNER_B, role="owner")
    db.add("profiles", id=STRANGER, role="owner")

    for key, slug, owner in (("A", "alpha", OWNER_A), ("B", "bravo", OWNER_B)):
        rid = f"rest-{key}"
        db.add("restaurants", id=rid, slug=slug, name=slug, is_active=True, settings={})
        db.add("restaurant_members", id=f"mem-{key}", restaurant_id=rid, user_id=owner, role="owner")
        db.add("menus", id=f"menu-{key}", restaurant_id=rid, name="Menu", is_active=True)
        db.add("categories", id=f"cat-{key}", menu_id=f"menu-{key}", name="Mains", sort_order=0)
        db.add("categories", id=f"cat-{key}2", menu_id=f"menu-{key}", name="Drinks", sort_order=1)
        for n in (1, 2):
            db.add(
                "menu_items",
                id=f"item-{key}{n}",
                restaurant_id=rid,
                menu_id=f"menu-{key}",
                category_id=f"cat-{key}",
                name=f"Dish {key}{n}",
                base_price=10.0 * n,
                sort_order=n,
                is_available=True,
                metadata={},
            )
        db.add(
            "upsell_rules",
            id=f"up-{key}",
            restaurant_id=rid,
            trigger_item_id=f"item-{key}1",
            offer_item_id=f"item-{key}2",
            discount_price=5,
            custom_message="",
            translations={},
        )
        db.add(
            "modifier_groups",
            id=f"grp-{key}",
            restaurant_id=rid,
            name="Sauce",
            selection_mode="single",
            min_select=0,
            max_select=1,
            sort_order=0,
        )


@pytest.fixture
def fake_db() -> FakeSupabase:
    db = FakeSupabase()
    seed(db)
    return db


@pytest.fixture
def client(fake_db: FakeSupabase):
    app.dependency_overrides[get_supabase_client] = lambda: fake_db
    app.dependency_overrides[get_db] = lambda: SupabaseDAL(client=fake_db)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def auth(who: str) -> dict[str, str]:
    return {"Authorization": f"Bearer tok-{who}"}
