"""Restaurant languages: supported_locales in settings, plan limit, default always included."""

from __future__ import annotations

from tests.conftest import OWNER_A, OWNER_B, SUPER, auth
from tests.test_owner_menus import _enterprise, _plan

H = auth(OWNER_A)


def _patch(client, body, headers=H):
    return client.patch("/api/owner/alpha/restaurant", json=body, headers=headers)


def _settings(fake_db, rid="rest-A"):
    return next(r for r in fake_db.tables["restaurants"] if r["id"] == rid)["settings"]


def test_free_plan_allows_two_languages(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "free")
    r = _patch(client, {"default_locale": "en", "supported_locales": ["en", "fr"]})
    assert r.status_code == 200, r.text
    assert _settings(fake_db)["supported_locales"] == ["en", "fr"]


def test_free_plan_refuses_a_third_language(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "free")
    r = _patch(client, {"supported_locales": ["en", "fr", "de"]})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "languages_limit"
    assert "supported_locales" not in _settings(fake_db)


def test_pro_plan_is_unlimited_and_default_is_always_included(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "pro")
    r = _patch(client, {"default_locale": "ru", "supported_locales": ["en", "fr", "de", "es"]})
    assert r.status_code == 200, r.text
    s = _settings(fake_db)
    assert s["default_locale"] == "ru" and s["supported_locales"] == ["ru", "en", "fr", "de", "es"]


def test_changing_only_the_default_adds_it_to_the_list(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "pro")
    _patch(client, {"default_locale": "en", "supported_locales": ["en"]})
    _patch(client, {"default_locale": "he"})
    assert _settings(fake_db)["supported_locales"] == ["he", "en"]


def test_unknown_or_empty_list_is_rejected(client, fake_db) -> None:
    assert _patch(client, {"supported_locales": ["en", "xx"]}).status_code == 422
    assert _patch(client, {"supported_locales": []}).status_code == 422


def test_superadmin_is_not_limited_by_plan(client, fake_db) -> None:
    _plan(fake_db, "rest-A", "free")
    r = _patch(client, {"supported_locales": ["en", "fr", "de"]}, auth(SUPER))
    assert r.status_code == 200, r.text


def test_other_tenant_cannot_patch(client, fake_db) -> None:
    assert _patch(client, {"supported_locales": ["en"]}, auth(OWNER_B)).status_code in (403, 404)


def test_menus_list_reports_languages_and_names_follow_default(client, fake_db) -> None:
    _enterprise(fake_db)
    _patch(client, {"default_locale": "fr", "supported_locales": ["fr", "en"]})
    body = client.get("/api/owner/alpha/menus", headers=H).json()
    assert body["default_locale"] == "fr" and body["supported_locales"] == ["fr", "en"]
    r = client.post("/api/owner/alpha/menus", json={"translations": {"fr": "Déjeuner", "en": "Lunch"}}, headers=H)
    assert r.status_code == 201, r.text
    assert r.json()["menu"]["name"] == "Déjeuner" and r.json()["menu"]["slug"] == "lunch"
