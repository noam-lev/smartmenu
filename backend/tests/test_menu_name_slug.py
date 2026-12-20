"""PATCH /menu: names in several languages at once, and the menu URL slug that follows them."""

from __future__ import annotations

from core.menu_slug import slugify_menu_name, unique_slug
from tests.conftest import OWNER_A, auth


def _menu(fake_db, rid_slug: str = "alpha"):
    rid = next(r["id"] for r in fake_db.tables["restaurants"] if r["slug"] == rid_slug)
    return next(m for m in fake_db.tables["menus"] if m["restaurant_id"] == rid)


def test_slugify() -> None:
    assert slugify_menu_name("Lunch Menu!") == "lunch-menu"
    assert slugify_menu_name("Café  Brunch") == "cafe-brunch"
    assert slugify_menu_name("תפריט ערב") == ""
    assert unique_slug("lunch", {"lunch", "lunch-2"}) == "lunch-3"


def test_patch_translations_sets_all_names_and_slug(client, fake_db) -> None:
    r = client.patch(
        "/api/owner/alpha/menu",
        json={"translations": {"he": "תפריט ערב", "en": "Dinner Menu"}},
        headers=auth(OWNER_A),
    )
    assert r.status_code == 200, r.text
    menu = r.json()["menu"]
    assert menu["translations"]["he"]["name"] == "תפריט ערב"
    assert menu["translations"]["en"]["name"] == "Dinner Menu"
    assert menu["slug"] == "dinner-menu"
    assert _menu(fake_db)["slug"] == "dinner-menu"


def test_hebrew_only_name_keeps_slug(client, fake_db) -> None:
    _menu(fake_db).update(slug="main-menu", name="תפריט ראשי")
    r = client.patch(
        "/api/owner/alpha/menu",
        json={"name": "תפריט", "locale": "he"},
        headers=auth(OWNER_A),
    )
    assert r.status_code == 200, r.text
    assert r.json()["menu"]["slug"] == "main-menu"


def test_patch_rejects_empty_and_unknown_locale(client) -> None:
    h = auth(OWNER_A)
    assert client.patch("/api/owner/alpha/menu", json={"translations": {}}, headers=h).status_code == 422
    assert (
        client.patch("/api/owner/alpha/menu", json={"translations": {"xx": "x"}}, headers=h).status_code
        == 422
    )


def test_current_is_reserved_for_following_the_schedule() -> None:
    assert unique_slug("current", set()) == "current-2"
