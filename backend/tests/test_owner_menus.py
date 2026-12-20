"""Owner menu management API: plan gating, limits, default rules, tenancy."""

from __future__ import annotations

from tests.conftest import OWNER_A, OWNER_B, SUPER, auth

H = auth(OWNER_A)


def _plan(fake_db, rid: str, tier: str) -> None:
    fake_db.tables["subscriptions"] = [
        s for s in fake_db.tables.get("subscriptions", []) if s.get("restaurant_id") != rid
    ]
    fake_db.add("subscriptions", id=f"sub-{rid}", restaurant_id=rid, plan_tier=tier, status="active",
                created_at="2026-01-01")


def _menus(fake_db, rid: str = "rest-A"):
    return [m for m in fake_db.tables["menus"] if m["restaurant_id"] == rid]


def _enterprise(fake_db) -> None:
    _plan(fake_db, "rest-A", "enterprise")
    _menus(fake_db)[0].update(slug="main-menu", is_default=True, kind="rotation", sort_order=0)


def test_list_is_open_to_all_plans_and_reports_lock(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "starter")
    body = client.get("/api/owner/alpha/menus", headers=H).json()
    assert body["multi_menu"] is False and body["can_add"] is False and body["max_menus"] == 1
    assert len(body["menus"]) == 1


def test_create_needs_pro_or_up(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "starter")
    r = client.post("/api/owner/alpha/menus", json={"translations": {"en": "Lunch"}}, headers=H)
    assert r.status_code == 403


def test_enterprise_create_list_and_limit(client, fake_db) -> None:
    _enterprise(fake_db)
    r = client.post(
        "/api/owner/alpha/menus",
        json={"translations": {"en": "Lunch Menu", "he": "תפריט צהריים"}, "kind": "parallel"},
        headers=H,
    )
    assert r.status_code == 201, r.text
    created = r.json()["menu"]
    assert created["slug"] == "lunch-menu" and created["kind"] == "parallel" and not created["is_default"]
    body = client.get("/api/owner/alpha/menus", headers=H).json()
    assert body["multi_menu"] and body["can_add"] and len(body["menus"]) == 2

    # Fill up to the limit of 10, then one more is refused.
    for n in range(8):
        assert client.post("/api/owner/alpha/menus", json={"translations": {"en": f"M{n}"}},
                           headers=H).status_code == 201
    over = client.post("/api/owner/alpha/menus", json={"translations": {"en": "One too many"}}, headers=H)
    assert over.status_code == 403 and over.json()["detail"]["code"] == "menu_limit"


def test_same_name_gets_unique_slug(client, fake_db) -> None:
    _enterprise(fake_db)
    for _ in range(2):
        r = client.post("/api/owner/alpha/menus", json={"translations": {"en": "Brunch"}}, headers=H)
    assert r.json()["menu"]["slug"] == "brunch-2"


def test_create_validates_input(client, fake_db) -> None:
    _enterprise(fake_db)
    post = lambda body: client.post("/api/owner/alpha/menus", json=body, headers=H)  # noqa: E731
    assert post({"translations": {}}).status_code == 400
    assert post({"translations": {"xx": "x"}}).status_code == 422
    assert post({"translations": {"en": "x"}, "kind": "weird"}).status_code == 422
    bad = post({"translations": {"en": "x"}, "schedule": {"version": 1, "windows": [{"days": [9]}]}})
    assert bad.status_code == 400 and bad.json()["detail"]["code"] == "invalid_schedule"


def test_patch_schedule_kind_and_visibility(client, fake_db) -> None:
    _enterprise(fake_db)
    client.post("/api/owner/alpha/menus", json={"translations": {"en": "Dinner"}}, headers=H)
    sched = {"version": 1, "windows": [{"days": [5, 5, 1], "start": "18:00", "end": "02:00"}]}
    r = client.patch("/api/owner/alpha/menus/dinner", json={"schedule": sched, "is_active": False}, headers=H)
    assert r.status_code == 200, r.text
    menu = r.json()["menu"]
    assert menu["schedule"]["windows"][0]["days"] == [1, 5] and menu["is_active"] is False
    cleared = client.patch("/api/owner/alpha/menus/dinner", json={"schedule": None}, headers=H)
    assert cleared.json()["menu"]["schedule"] is None
    assert client.patch("/api/owner/alpha/menus/nope", json={"is_active": True}, headers=H).status_code == 404
    assert client.patch("/api/owner/alpha/menus/dinner", json={}, headers=H).status_code == 400


def test_default_menu_cannot_be_hidden_or_parallel_or_deleted(client, fake_db) -> None:
    _enterprise(fake_db)
    for body in ({"is_active": False}, {"kind": "parallel"}):
        r = client.patch("/api/owner/alpha/menus/main-menu", json=body, headers=H)
        assert r.status_code == 409 and r.json()["detail"]["code"] == "default_menu_rules"
    d = client.delete("/api/owner/alpha/menus/main-menu", headers=H)
    assert d.status_code == 409


def test_set_default_swaps_and_rejects_parallel(client, fake_db) -> None:
    _enterprise(fake_db)
    client.post("/api/owner/alpha/menus", json={"translations": {"en": "Evening"}}, headers=H)
    client.post("/api/owner/alpha/menus",
                json={"translations": {"en": "Bar"}, "kind": "parallel"}, headers=H)
    ok = client.post("/api/owner/alpha/menus/evening/default", headers=H)
    assert ok.status_code == 200 and ok.json()["menu"]["is_default"]
    assert [m["slug"] for m in _menus(fake_db) if m["is_default"]] == ["evening"]
    bad = client.post("/api/owner/alpha/menus/bar/default", headers=H)
    assert bad.status_code == 409
    assert client.post("/api/owner/alpha/menus/ghost/default", headers=H).status_code == 404


def test_delete_non_default_menu(client, fake_db) -> None:
    _enterprise(fake_db)
    client.post("/api/owner/alpha/menus", json={"translations": {"en": "Temp"}}, headers=H)
    assert client.delete("/api/owner/alpha/menus/temp", headers=H).status_code == 200
    assert client.delete("/api/owner/alpha/menus/temp", headers=H).status_code == 404
    assert len(_menus(fake_db)) == 1


def test_reorder_requires_every_slug_once(client, fake_db) -> None:
    _enterprise(fake_db)
    client.post("/api/owner/alpha/menus", json={"translations": {"en": "Two"}}, headers=H)
    r = client.put("/api/owner/alpha/menus/reorder", json={"menu_slugs": ["two", "main-menu"]}, headers=H)
    assert r.status_code == 200
    assert {m["slug"]: m["sort_order"] for m in _menus(fake_db)} == {"two": 0, "main-menu": 1}
    for bad in (["two"], ["two", "two"], ["two", "main-menu", "x"]):
        assert client.put("/api/owner/alpha/menus/reorder", json={"menu_slugs": bad},
                          headers=H).status_code == 400


def test_duplicate_goes_through_the_db_function(client, fake_db) -> None:
    _enterprise(fake_db)
    r = client.post("/api/owner/alpha/menus/main-menu/duplicate",
                    json={"translations": {"en": "Menu copy"}}, headers=H)
    assert r.status_code == 201, r.text
    assert r.json()["menu"]["is_default"] is False and r.json()["menu"]["is_active"] is False
    assert [c[0] for c in fake_db.rpc_calls if c[0] == "duplicate_menu"] == ["duplicate_menu"]
    assert client.post("/api/owner/alpha/menus/ghost/duplicate", json={}, headers=H).status_code == 404


def test_rename_on_smaller_plan_is_allowed_but_schedule_is_not(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "starter")
    _menus(fake_db)[0].update(slug="main-menu", is_default=True)
    ok = client.patch("/api/owner/alpha/menus/main-menu", json={"translations": {"en": "Dinner"}}, headers=H)
    assert ok.status_code == 200 and ok.json()["menu"]["slug"] == "dinner"
    sched = {"version": 1, "windows": []}
    assert client.patch("/api/owner/alpha/menus/dinner", json={"schedule": sched}, headers=H).status_code == 403


def test_other_restaurants_menus_are_untouchable(client, fake_db) -> None:
    _enterprise(fake_db)
    _plan(fake_db, "rest-B", "enterprise")
    client.post("/api/owner/alpha/menus", json={"translations": {"en": "Secret"}}, headers=H)
    hb = auth(OWNER_B)
    assert client.patch("/api/owner/bravo/menus/secret", json={"is_active": False}, headers=hb).status_code == 404
    assert client.delete("/api/owner/bravo/menus/secret", headers=hb).status_code == 404
    assert client.get("/api/owner/alpha/menus", headers=hb).status_code == 403
    assert [m["slug"] for m in client.get("/api/owner/bravo/menus", headers=hb).json()["menus"]] != ["secret"]


def test_superadmin_is_never_locked(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "free")
    r = client.post("/api/owner/alpha/menus", json={"translations": {"en": "Admin made"}}, headers=auth(SUPER))
    assert r.status_code == 201


def test_categories_follow_the_menu_query_param(client, fake_db) -> None:
    _enterprise(fake_db)
    client.post("/api/owner/alpha/menus", json={"translations": {"en": "Side"}}, headers=H)
    side_id = next(m["id"] for m in _menus(fake_db) if m["slug"] == "side")
    r = client.post("/api/owner/alpha/categories?menu=side", json={"name": "Salads", "locale": "en"}, headers=H)
    assert r.status_code == 200, r.text
    row = next(c for c in fake_db.tables["categories"] if c["id"] == r.json()["category"]["id"])
    assert row["menu_id"] == side_id
    # Without ?menu the default menu is used.
    r2 = client.post("/api/owner/alpha/categories", json={"name": "Soups", "locale": "en"}, headers=H)
    row2 = next(c for c in fake_db.tables["categories"] if c["id"] == r2.json()["category"]["id"])
    assert row2["menu_id"] == "menu-A"
    assert client.post("/api/owner/alpha/categories?menu=ghost", json={"name": "X", "locale": "en"},
                       headers=H).status_code == 400


def test_timezone_setting_is_validated(client, fake_db) -> None:
    ok = client.patch("/api/owner/alpha/restaurant", json={"timezone": "Europe/London"}, headers=H)
    assert ok.status_code == 200, ok.text
    assert next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")["settings"]["timezone"] == "Europe/London"
    assert client.patch("/api/owner/alpha/restaurant", json={"timezone": "Mars/Base"}, headers=H).status_code == 422
    reset = client.patch("/api/owner/alpha/restaurant", json={"timezone": None}, headers=H)
    assert reset.status_code == 200
    assert "timezone" not in next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")["settings"]


def test_my_restaurants_reports_menu_plan_flags(client, fake_db) -> None:
    # The fake client does not model PostgREST embeds, so put the embedded rows in by hand.
    restaurant = next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")
    restaurant["subscriptions"] = [{"plan_tier": "starter", "created_at": "2026-01-01"}]
    row = client.get("/api/owner/me/restaurants", headers=H).json()["restaurants"][0]
    assert row["multi_menu"] is False and row["max_menus"] == 1
    restaurant["subscriptions"].append({"plan_tier": "pro", "created_at": "2026-03-01"})
    row = client.get("/api/owner/me/restaurants", headers=H).json()["restaurants"][0]
    assert row["multi_menu"] is True and row["max_menus"] == 10


def test_list_reports_the_schedule_timezone(client, fake_db) -> None:
    assert client.get("/api/owner/alpha/menus", headers=H).json()["timezone"] == "Asia/Jerusalem"
    rest = next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")
    rest["settings"] = {"timezone": "Europe/London"}
    assert client.get("/api/owner/alpha/menus", headers=H).json()["timezone"] == "Europe/London"


def test_pro_plan_can_add_menus(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "pro")
    body = client.get("/api/owner/alpha/menus", headers=H).json()
    assert body["multi_menu"] is True and body["can_add"] is True and body["max_menus"] == 10
    r = client.post("/api/owner/alpha/menus", json={"translations": {"en": "Lunch"}}, headers=H)
    assert r.status_code == 201, r.text


def test_plan_change_works_while_subscription_row_is_still_trialing(client, fake_db) -> None:
    """Regression: a self-signup row has status 'trialing'; the superadmin only changes the tier."""
    _plan(fake_db, "rest-A", "enterprise")
    next(s for s in fake_db.tables["subscriptions"] if s["restaurant_id"] == "rest-A")["status"] = "trialing"
    body = client.get("/api/owner/alpha/menus", headers=H).json()
    assert body["multi_menu"] is True and body["can_add"] is True
