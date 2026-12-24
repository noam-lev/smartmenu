"""Self-signup wizard API (stage 6c) against the in-memory fake Supabase."""

from __future__ import annotations

import time
from typing import Any

import pytest

from api.routes import onboarding as ob
from core import features as q
from models.schemas import SourceMenu
from tests.conftest import OWNER_A, STRANGER, auth

MENU = SourceMenu.model_validate(
    {"categories": [{"name": "Mains", "items": [{"name": "Schnitzel", "base_price": 55}]}]}
)


@pytest.fixture(autouse=True)
def stubs(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"fail": False, "parses": 0}
    monkeypatch.setattr(ob, "upload_image", lambda data, folder, content_type: f"https://img/{folder}/{len(data)}")

    async def fake_scan(urls: list[str], source_locale: str) -> dict[str, Any]:
        state["parses"] += 1
        if state["fail"]:
            raise RuntimeError("gpt down")
        return MENU.model_dump()

    monkeypatch.setattr(ob, "scan_menu", fake_scan)
    return state


def _scanned() -> dict[str, Any]:
    """The scanned menu as the wizard holds it after review (current format)."""
    return {"categories": [{"name": c.name, "translations": {}, "items": [
        {"name": i.name, "description": i.description, "base_price": i.base_price, "translations": {}}
        for i in c.items]} for c in MENU.categories]}


def _draft(client, who=STRANGER, slug="new-cafe", **extra):
    body = {"restaurant_name": "New Cafe", "slug": slug, "accept_terms": True, **extra}
    return client.post("/api/onboarding/drafts", json=body, headers=auth(who))


def _upload(client, draft_id, who=STRANGER):
    files = [("files", ("menu.jpg", b"jpegbytes", "image/jpeg"))]
    return client.post(f"/api/onboarding/drafts/{draft_id}/images", files=files, headers=auth(who))


def _parse_and_wait(client, draft_id, who=STRANGER):
    r = client.post(f"/api/onboarding/drafts/{draft_id}/parse", json={}, headers=auth(who))
    if r.status_code != 202:
        return r
    for _ in range(50):
        d = client.get(f"/api/onboarding/drafts/{draft_id}", headers=auth(who)).json()
        if d["status"] != "parsing":
            return d
        time.sleep(0.02)
    raise AssertionError("parse did not finish")


def test_requires_login(client) -> None:
    assert client.get("/api/onboarding/status").status_code == 401
    assert client.post("/api/onboarding/drafts", json={}).status_code == 401


def test_full_flow_creates_trial_restaurant_owned_by_user(client, fake_db) -> None:
    r = _draft(client)
    assert r.status_code == 201, r.text
    draft_id = r.json()["id"]
    assert "user_id" not in r.json()
    assert _upload(client, draft_id).json()["status"] == "uploaded"
    assert _parse_and_wait(client, draft_id)["status"] == "parsed"

    r = client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(STRANGER))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["menu_path"] == "/restaurants/new-cafe/menus/main-menu"
    rest = next(x for x in fake_db.tables["restaurants"] if x["slug"] == "new-cafe")
    assert any(m["restaurant_id"] == rest["id"] and m["user_id"] == STRANGER
               for m in fake_db.tables["restaurant_members"])
    sub = next(s for s in fake_db.tables["subscriptions"] if s["restaurant_id"] == rest["id"])
    assert sub["status"] == "trialing"
    _, params = fake_db.rpc_calls[-1]
    assert params["p_enforce_limit"] is True and params["p_spec"]["trial_days"] == q.TRIAL_DAYS
    # publishing twice is refused
    assert client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(STRANGER)).status_code == 409


def test_terms_slug_and_locale_validation(client) -> None:
    assert _draft(client, accept_terms=False).json()["detail"]["reason"] == "terms_required"
    assert _draft(client, slug="alpha").status_code == 409  # taken
    assert _draft(client, slug="login").json()["detail"]["reason"] == "slug_reserved"
    assert _draft(client, slug="Bad Slug!").json()["detail"]["reason"] == "slug_invalid"
    assert _draft(client, default_locale="xx").status_code == 400


def test_slug_check_suggests_alternatives(client) -> None:
    r = client.get("/api/onboarding/slug-available/alpha", headers=auth(STRANGER)).json()
    assert r["available"] is False and r["suggestions"][0] == "alpha-2"
    assert client.get("/api/onboarding/slug-available/fresh-name", headers=auth(STRANGER)).json()["available"]


def test_draft_belongs_to_its_creator(client) -> None:
    draft_id = _draft(client).json()["id"]
    assert client.get(f"/api/onboarding/drafts/{draft_id}", headers=auth(OWNER_A)).status_code == 404
    assert _upload(client, draft_id, who=OWNER_A).status_code == 404


def test_user_can_list_only_their_own_open_drafts(client) -> None:
    draft_id = _draft(client).json()["id"]
    mine = client.get("/api/onboarding/drafts", headers=auth(STRANGER)).json()["drafts"]
    assert [d["id"] for d in mine] == [draft_id]
    assert "user_id" not in mine[0]
    assert client.get("/api/onboarding/drafts", headers=auth(OWNER_A)).json()["drafts"] == []


def test_unpaid_account_gets_two_parses_then_is_stopped(client, stubs) -> None:
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    for _ in range(q.PLAN_LIMITS["free"]["max_scans"]):
        assert _parse_and_wait(client, draft_id)["status"] == "parsed"
    r = _parse_and_wait(client, draft_id)
    assert r.status_code == 429 and r.json()["detail"]["reason"] == "trial_parse_limit"
    assert stubs["parses"] == q.PLAN_LIMITS["free"]["max_scans"]


def test_superadmin_scan_limit_is_the_enforced_limit(client, stubs, fake_db) -> None:
    from db.stores.plan_limits import reset_cache

    reset_cache()
    fake_db.add("platform_settings", key="plan_limits", value={"free": {"max_scans": 1}})
    st = client.get("/api/onboarding/status", headers=auth(STRANGER)).json()
    assert st["parse_limit"] == 1 and st["parse_limit_period"] == "total"
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    assert _parse_and_wait(client, draft_id)["status"] == "parsed"
    r = _parse_and_wait(client, draft_id)
    assert r.status_code == 429 and r.json()["detail"]["reason"] == "trial_parse_limit"
    reset_cache()


def test_paid_account_uses_its_plan_scans_per_day(client, stubs, fake_db) -> None:
    from db.stores.plan_limits import reset_cache

    reset_cache()
    fake_db.add("subscriptions", id="sub-A", restaurant_id="rest-A", plan_tier="pro", status="active",
                created_at="2026-01-01")
    fake_db.add("platform_settings", key="plan_limits", value={"pro": {"max_scans": 2}})
    st = client.get("/api/onboarding/status", headers=auth(OWNER_A)).json()
    assert st["parse_limit"] == 2 and st["parse_limit_period"] == "day"
    draft_id = _draft(client, who=OWNER_A, slug="second-place").json()["id"]
    _upload(client, draft_id, who=OWNER_A)
    for _ in range(2):
        assert _parse_and_wait(client, draft_id, who=OWNER_A)["status"] == "parsed"
    r = _parse_and_wait(client, draft_id, who=OWNER_A)
    assert r.status_code == 429 and r.json()["detail"]["reason"] == "daily_parse_limit"
    reset_cache()


def test_paid_account_is_also_capped_per_30_days(client, stubs, fake_db) -> None:
    from db.stores.plan_limits import reset_cache

    reset_cache()
    fake_db.add("subscriptions", id="sub-A", restaurant_id="rest-A", plan_tier="pro", status="active",
                created_at="2026-01-01")
    fake_db.add("platform_settings", key="plan_limits", value={"pro": {"max_scans_month": 1}})
    st = client.get("/api/onboarding/status", headers=auth(OWNER_A)).json()
    assert st["parse_limit"] == 1 and st["parse_limit_period"] == "month"
    draft_id = _draft(client, who=OWNER_A, slug="second-place").json()["id"]
    _upload(client, draft_id, who=OWNER_A)
    assert _parse_and_wait(client, draft_id, who=OWNER_A)["status"] == "parsed"
    r = _parse_and_wait(client, draft_id, who=OWNER_A)
    assert r.status_code == 429 and r.json()["detail"]["reason"] == "monthly_parse_limit"
    reset_cache()


def test_failed_parse_is_refunded(client, stubs, fake_db) -> None:
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    stubs["fail"] = True
    assert _parse_and_wait(client, draft_id)["status"] == "failed"
    assert not [e for e in fake_db.tables.get("usage_events", []) if e["kind"] == "parse"]


def test_restaurant_limit_blocks_new_drafts(client, fake_db) -> None:
    # OWNER_A owns one restaurant; drop their limit to 1
    next(p for p in fake_db.tables["profiles"] if p["id"] == OWNER_A)["max_restaurants"] = 1
    r = _draft(client, who=OWNER_A)
    assert r.status_code == 403 and r.json()["detail"]["reason"] == "restaurant_limit"


def test_scan_needs_no_second_captcha_for_a_signed_in_user(client) -> None:
    """Sign-up is behind Turnstile; the scan relies on sign-in plus quotas."""
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    assert _parse_and_wait(client, draft_id)["status"] == "parsed"


def test_review_edits_are_saved_and_published(client, fake_db) -> None:
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    _parse_and_wait(client, draft_id)
    edited = _scanned()
    edited["categories"][0]["items"][0]["base_price"] = 60
    r = client.patch(f"/api/onboarding/drafts/{draft_id}", json={"parsed_menu": edited}, headers=auth(STRANGER))
    assert r.status_code == 200, r.text
    client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(STRANGER))
    assert any(i["base_price"] == 60 for i in fake_db.tables["menu_items"])


def test_publish_sends_signup_emails_and_survives_their_failure(client, monkeypatch) -> None:
    sent: list[tuple[Any, ...]] = []
    monkeypatch.setattr(ob, "notify_signup", lambda *a: sent.append(a))
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    _parse_and_wait(client, draft_id)
    r = client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(STRANGER))
    assert r.status_code == 200, r.text
    assert len(sent) == 1 and sent[0][2:] == ("New Cafe", "new-cafe", "en")


def test_signup_emails_are_best_effort(monkeypatch) -> None:
    from core.config import Settings
    from services import signup_email as se

    calls: list[dict[str, Any]] = []

    def boom(settings, payload):
        calls.append(payload)
        raise RuntimeError("resend down")

    monkeypatch.setattr(se, "_post_resend", boom)
    s = Settings()
    s.resend_api_key = "k"
    se.send_signup_emails(s, owner_email="o@x.com", restaurant_name="N", slug="n", locale="en")
    assert len(calls) == 2  # welcome + team notice, both attempted, no exception escapes
    calls.clear()
    s.resend_api_key = ""
    se.send_signup_emails(s, owner_email="o@x.com", restaurant_name="N", slug="n", locale="en")
    assert calls == []


def test_new_restaurant_is_noindex_until_the_window_ends(client, fake_db) -> None:
    from datetime import UTC, datetime, timedelta

    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    _parse_and_wait(client, draft_id)
    client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(STRANGER))
    row = next(r for r in fake_db.tables["restaurants"] if r["slug"] == "new-cafe")
    row["noindex_until"] = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    assert client.get("/api/diner/menus/new-cafe/indexing").json()["noindex"] is True
    assert "new-cafe" not in [r["slug"] for r in client.get("/api/diner/sitemap").json()["restaurants"]]
    row["noindex_until"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    info = client.get("/api/diner/menus/new-cafe/indexing").json()
    assert info["noindex"] is False and info["default_locale"] in info["locales"]
    listed = {r["slug"]: r for r in client.get("/api/diner/sitemap").json()["restaurants"]}
    assert listed["new-cafe"]["locales"] == info["locales"]
    assert client.get("/api/diner/menus/nope/indexing").json() == {"noindex": False, "default_locale": None, "locales": []}


CLOUD = "https://res.cloudinary.com/demo/image/upload/"


def test_media_upload_returns_a_url_and_is_limited(client, fake_db, monkeypatch) -> None:
    draft_id = _draft(client).json()["id"]
    r = client.post(f"/api/onboarding/drafts/{draft_id}/media",
                    files={"file": ("a.jpg", b"123", "image/jpeg")}, headers=auth(STRANGER))
    assert r.status_code == 200 and r.json()["url"].startswith("https://img/")
    bad = client.post(f"/api/onboarding/drafts/{draft_id}/media",
                      files={"file": ("a.txt", b"123", "text/plain")}, headers=auth(STRANGER))
    assert bad.status_code == 400
    other = client.post(f"/api/onboarding/drafts/{draft_id}/media",
                        files={"file": ("a.jpg", b"1", "image/jpeg")}, headers=auth(OWNER_A))
    assert other.status_code == 404
    monkeypatch.setattr(q, "MEDIA_UPLOADS_PER_DAY", 1)
    limited = client.post(f"/api/onboarding/drafts/{draft_id}/media",
                          files={"file": ("a.jpg", b"1", "image/jpeg")}, headers=auth(STRANGER))
    assert limited.status_code == 429


def test_banner_and_item_photos_are_published_and_foreign_urls_rejected(client, fake_db) -> None:
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    _parse_and_wait(client, draft_id)
    menu = _scanned()
    menu["categories"][0]["items"][0]["image_url"] = CLOUD + "schnitzel.jpg"
    menu["banner_image_url"] = CLOUD + "banner.jpg"
    r = client.patch(f"/api/onboarding/drafts/{draft_id}", json={"parsed_menu": menu}, headers=auth(STRANGER))
    assert r.status_code == 200, r.text
    evil = {**menu, "banner_image_url": "https://evil.example/x.jpg"}
    assert client.patch(f"/api/onboarding/drafts/{draft_id}", json={"parsed_menu": evil},
                        headers=auth(STRANGER)).status_code == 422
    client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(STRANGER))
    spec = next(p for n, p in fake_db.rpc_calls if n == "create_restaurant_for_owner")["p_spec"]
    assert spec["banner_image_url"] == CLOUD + "banner.jpg"
    assert spec["item_images"] == {"0-0": CLOUD + "schnitzel.jpg"}


def test_spec_categories_carry_generic_and_legacy_keys() -> None:
    from core.draft_menu import to_spec_categories

    menu = {"categories": [{"name": "Entrées", "translations": {"en": {"name": "Starters"}}, "items": [
        {"name": "Soupe", "description": "Chaude", "base_price": 9,
         "translations": {"en": {"name": "Soup", "description": "Hot"}, "de": {"name": "Suppe", "description": ""}}}]}]}
    cat = to_spec_categories(menu, "fr")[0]
    item = cat["items"][0]
    assert cat["name"] == "Entrées" and item["translations"]["de"]["name"] == "Suppe"
    # legacy keys keep an un-migrated database storing the base text and the English text
    assert cat["name_he"] == "Entrées" and cat["name_en"] == "Starters"
    assert item["name_he"] == "Soupe" and item["description_he"] == "Chaude"
    assert item["name_en"] == "Soup" and item["description_en"] == "Hot"


def test_base_text_falls_back_to_a_translation_when_the_source_is_empty() -> None:
    from core.draft_menu import to_spec_categories

    menu = {"categories": [{"name": "", "translations": {"en": {"name": "Starters"}}, "items": [
        {"name": "", "base_price": 1, "translations": {"en": {"name": "Soup"}}}]}]}
    cat = to_spec_categories(menu, "he")[0]
    assert cat["name"] == "Starters" and cat["items"][0]["name"] == "Soup"


def test_legacy_drafts_are_upgraded() -> None:
    from core.draft_menu import coerce_menu

    legacy = {"categories": [{"name_he": "עיקריות", "name_en": "Mains", "items": [
        {"name_he": "שניצל", "name_en": "Schnitzel", "description_he": "חם", "base_price": 55}]}]}
    out = coerce_menu(legacy, "he")
    assert out["categories"][0]["name"] == "עיקריות"
    assert out["categories"][0]["translations"] == {"en": {"name": "Mains"}}
    item = out["categories"][0]["items"][0]
    assert item["name"] == "שניצל" and item["description"] == "חם"
    assert item["translations"]["en"]["name"] == "Schnitzel"
    english = coerce_menu({"categories": [{"name_he": "", "name_en": "Mains", "items": []}]}, "en")
    assert english["categories"][0]["name"] == "Mains" and english["categories"][0]["translations"] == {}


def test_signup_language_is_saved_and_used_for_the_welcome_email(client, fake_db, monkeypatch) -> None:
    fake_db.add("profiles", id=STRANGER, email="s@x.com")
    d = _draft(client, ui_lang="en", default_locale="he").json()
    prof = next(p for p in fake_db.tables["profiles"] if p["id"] == STRANGER)
    assert prof["locale"] == "en"
    calls: list[str] = []
    monkeypatch.setattr(ob, "notify_signup", lambda c, u, n, s, locale: calls.append(locale))
    _upload(client, d["id"])
    _parse_and_wait(client, d["id"])
    assert client.post(f"/api/onboarding/drafts/{d['id']}/publish", headers=auth(STRANGER)).status_code == 200
    assert calls == ["en"]  # the sign-up language wins over the menu language ("he")


def test_invalid_ui_lang_is_ignored(client, fake_db) -> None:
    fake_db.add("profiles", id=STRANGER, email="s@x.com")
    assert _draft(client, ui_lang="xx").status_code in (200, 201)
    prof = next(p for p in fake_db.tables["profiles"] if p["id"] == STRANGER)
    assert prof.get("locale") is None


def test_translate_before_a_scan_or_edit_is_not_ready(client) -> None:
    d = _draft(client, default_locale="en").json()
    # an old client may still send the legacy he/en shape; it is upgraded on save
    client.patch(f"/api/onboarding/drafts/{d['id']}", headers=auth(STRANGER), json={"parsed_menu": {
        "categories": [{"name_he": "", "name_en": "Mains", "items": [
            {"name_he": "", "name_en": "Schnitzel", "base_price": 55}]}]}})
    _upload(client, d["id"])
    r = client.post(f"/api/onboarding/drafts/{d['id']}/translate", headers=auth(STRANGER))
    assert r.status_code == 409  # not scanned/parsed yet


def test_merge_translation_copies_only_target_text() -> None:
    from core.draft_menu import merge_translation

    menu = {"categories": [{"name": "Mains", "translations": {}, "items": [
        {"name": "Soup", "description": None, "base_price": 10, "translations": {}}]}]}
    tr = {"categories": [{"name": "עיקריות", "items": [
        {"name": "מרק", "description": "חם", "base_price": 99}]}]}
    assert merge_translation(menu, tr, "he")
    assert menu["categories"][0]["name"] == "Mains"
    assert menu["categories"][0]["translations"]["he"] == {"name": "עיקריות"}
    item = menu["categories"][0]["items"][0]
    assert item["base_price"] == 10 and item["translations"]["he"] == {"name": "מרק", "description": "חם"}
    assert not merge_translation(menu, {"categories": []}, "he")


# ---- add a menu to an existing restaurant (multi-menu PR 4) ----------------------------
from tests.test_owner_menus import H as OWNER_H, _enterprise  # noqa: E402


def _add_menu_draft(client, who=OWNER_A, name="Brunch", slug="alpha"):
    return client.post("/api/onboarding/drafts/add-menu", json={"restaurant_slug": slug, "menu_name": name},
                       headers=auth(who))


def test_add_menu_needs_enterprise_and_membership(client, fake_db) -> None:
    r = _add_menu_draft(client)
    assert r.status_code == 403 and r.json()["detail"]["reason"] == "forbidden_plan"
    _enterprise(fake_db)
    assert _add_menu_draft(client, who=STRANGER).status_code == 403
    assert _add_menu_draft(client, slug="nope").status_code == 404


def test_add_menu_flow_publishes_a_new_menu_not_a_restaurant(client, fake_db) -> None:
    _enterprise(fake_db)
    restaurants_before = len(fake_db.tables["restaurants"])
    d = _add_menu_draft(client)
    assert d.status_code == 201, d.text
    body = d.json()
    assert body["target_restaurant_id"] and body["menu_name"] == "Brunch"
    draft_id = body["id"]
    # name/slug of the target restaurant are not editable
    assert client.patch(f"/api/onboarding/drafts/{draft_id}", json={"slug": "other-slug"},
                        headers=auth(OWNER_A)).status_code == 400
    _upload(client, draft_id, OWNER_A)
    assert _parse_and_wait(client, draft_id, OWNER_A)["status"] == "parsed"
    r = client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(OWNER_A))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["menu_slug"] == "brunch" and out["admin_path"] == "/restaurants/alpha/admin?menu=brunch"
    assert out["items_imported"] == 1
    assert len(fake_db.tables["restaurants"]) == restaurants_before
    added = next(m for m in fake_db.tables["menus"] if m.get("slug") == "brunch")
    assert added["kind"] == "parallel" and not added["is_default"]
    assert client.get("/api/owner/alpha/menus", headers=OWNER_H).json()["menus"][-1]["slug"] == "brunch"
    # publishing twice is refused
    again = client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(OWNER_A))
    assert again.status_code == 409


def test_add_menu_respects_the_menu_limit(client, fake_db) -> None:
    _enterprise(fake_db)
    for i in range(9):
        client.post("/api/owner/alpha/menus", json={"translations": {"en": f"Extra {i}"}, "kind": "parallel"},
                    headers=OWNER_H)
    r = _add_menu_draft(client)
    assert r.status_code == 403 and r.json()["detail"]["reason"] == "menu_limit"


def _fake_translate(prefix: str):
    async def fake(menu, source_locale, target_locale):
        out = menu.model_copy(deep=True)
        out.categories[0].name = f"{prefix}{out.categories[0].name}"
        out.categories[0].items[0].name = f"{prefix}{out.categories[0].items[0].name}"
        out.categories[0].items[0].base_price = 999  # must be ignored
        return out

    return fake


MANUAL = {"categories": [{"name": "Mains", "translations": {}, "items": [
    {"name": "Schnitzel", "base_price": 55, "translations": {}}]}]}


def test_wizard_translation_respects_the_daily_cap(client, monkeypatch) -> None:
    from core.features import PLAN_LIMITS

    monkeypatch.setitem(PLAN_LIMITS["free"], "max_translations", 1)
    monkeypatch.setattr(ob, "translate_source_menu", _fake_translate("he:"))
    d = _draft(client, default_locale="en").json()
    client.patch(f"/api/onboarding/drafts/{d['id']}", headers=auth(STRANGER), json={"parsed_menu": MANUAL})
    r = client.post(f"/api/onboarding/drafts/{d['id']}/translate", json={"target_locale": "he"}, headers=auth(STRANGER))
    assert r.status_code == 429 and r.json()["detail"]["reason"] == "translate_daily_limit"


def test_manual_menu_can_be_translated_and_published_without_a_scan(client, monkeypatch, fake_db) -> None:
    monkeypatch.setattr(ob, "translate_source_menu", _fake_translate("he:"))
    d = _draft(client, default_locale="en").json()
    patched = client.patch(f"/api/onboarding/drafts/{d['id']}", headers=auth(STRANGER), json={"parsed_menu": MANUAL})
    assert patched.json()["status"] == "parsed"
    r = client.post(f"/api/onboarding/drafts/{d['id']}/translate", json={"target_locale": "he"}, headers=auth(STRANGER))
    assert r.status_code == 200, r.text
    item = r.json()["parsed_menu"]["categories"][0]["items"][0]
    assert item["translations"]["he"]["name"] == "he:Schnitzel" and item["base_price"] == 55
    assert client.post(f"/api/onboarding/drafts/{d['id']}/publish", headers=auth(STRANGER)).status_code == 200
    settings = next(r for r in fake_db.tables["restaurants"] if r["slug"] == "new-cafe")["settings"]
    assert settings["default_locale"] == "en" and settings["supported_locales"] == ["en", "he"]


def test_any_source_language_is_published_with_its_languages(client, monkeypatch, fake_db) -> None:
    monkeypatch.setattr(ob, "translate_source_menu", _fake_translate("de:"))
    d = _draft(client, default_locale="fr").json()
    client.patch(f"/api/onboarding/drafts/{d['id']}", headers=auth(STRANGER), json={"parsed_menu": MANUAL})
    assert client.post(f"/api/onboarding/drafts/{d['id']}/translate", json={"target_locale": "de"},
                       headers=auth(STRANGER)).status_code == 200
    assert client.post(f"/api/onboarding/drafts/{d['id']}/publish", headers=auth(STRANGER)).status_code == 200
    spec = next(p for n, p in fake_db.rpc_calls if n == "create_restaurant_for_owner")["p_spec"]
    assert spec["default_locale"] == "fr" and spec["supported_locales"] == ["fr", "de"]
    assert spec["categories"][0]["items"][0]["translations"]["de"]["name"] == "de:Schnitzel"
    settings = next(r for r in fake_db.tables["restaurants"] if r["slug"] == "new-cafe")["settings"]
    assert settings["default_locale"] == "fr" and settings["supported_locales"] == ["fr", "de"]


def test_free_plan_wizard_allows_two_languages_only(client, monkeypatch) -> None:
    monkeypatch.setattr(ob, "translate_source_menu", _fake_translate("x:"))
    d = _draft(client, default_locale="en").json()
    client.patch(f"/api/onboarding/drafts/{d['id']}", headers=auth(STRANGER), json={"parsed_menu": MANUAL})
    assert client.post(f"/api/onboarding/drafts/{d['id']}/translate", json={"target_locale": "fr"},
                       headers=auth(STRANGER)).status_code == 200
    r = client.post(f"/api/onboarding/drafts/{d['id']}/translate", json={"target_locale": "de"}, headers=auth(STRANGER))
    assert r.status_code == 403 and r.json()["detail"]["reason"] == "languages_limit"
    same = client.post(f"/api/onboarding/drafts/{d['id']}/translate", json={"target_locale": "en"}, headers=auth(STRANGER))
    assert same.status_code == 400
    bad = client.post(f"/api/onboarding/drafts/{d['id']}/translate", json={"target_locale": "xx"}, headers=auth(STRANGER))
    assert bad.status_code == 400


def test_parse_scans_in_the_chosen_language(client, monkeypatch) -> None:
    seen: list[str] = []

    async def fake_parse(urls, source_locale):
        seen.append(source_locale)
        return MENU.model_dump()

    monkeypatch.setattr(ob, "scan_menu", fake_parse)
    d = _draft(client, default_locale="ru").json()
    _upload(client, d["id"])
    done = _parse_and_wait(client, d["id"])
    assert seen == ["ru"] and done["parsed_menu"]["categories"][0]["name"] == "Mains"


def test_translate_before_any_dishes_is_a_clear_error(client) -> None:
    d = _draft(client).json()
    r = client.post(f"/api/onboarding/drafts/{d['id']}/translate", headers=auth(STRANGER))
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "not_ready"


def test_draft_can_be_deleted_by_its_owner_only(client) -> None:
    draft_id = _draft(client).json()["id"]
    assert client.delete(f"/api/onboarding/drafts/{draft_id}", headers=auth(OWNER_A)).status_code == 404
    assert client.get(f"/api/onboarding/drafts/{draft_id}", headers=auth(STRANGER)).status_code == 200
    assert client.delete(f"/api/onboarding/drafts/{draft_id}").status_code == 401
    assert client.delete(f"/api/onboarding/drafts/{draft_id}", headers=auth(STRANGER)).status_code == 204
    assert client.get(f"/api/onboarding/drafts/{draft_id}", headers=auth(STRANGER)).status_code == 404
    assert client.get("/api/onboarding/drafts", headers=auth(STRANGER)).json()["drafts"] == []


def test_deleting_a_scanned_draft_does_not_refund_the_scan(client, fake_db) -> None:
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    _parse_and_wait(client, draft_id)
    assert client.delete(f"/api/onboarding/drafts/{draft_id}", headers=auth(STRANGER)).status_code == 204
    assert [e for e in fake_db.tables.get("usage_events", []) if e["kind"] == "parse"]


def test_published_draft_cannot_be_deleted(client) -> None:
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    _parse_and_wait(client, draft_id)
    assert client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(STRANGER)).status_code == 200
    r = client.delete(f"/api/onboarding/drafts/{draft_id}", headers=auth(STRANGER))
    assert r.status_code == 409 and r.json()["detail"]["reason"] == "draft_locked"


@pytest.mark.parametrize("env,root", [("dev", "smartmenu-dev"), ("production", "smartmenu-prod")])
def test_draft_uploads_go_to_the_environment_folder(client, fake_db, monkeypatch, env, root) -> None:
    monkeypatch.setenv("ENVIRONMENT", env)
    draft_id = _draft(client).json()["id"]
    pages = _upload(client, draft_id).json()["image_urls"]
    assert pages and all(u.startswith(f"https://img/{root}/drafts/{draft_id}/") for u in pages)
    media = client.post(f"/api/onboarding/drafts/{draft_id}/media",
                        files={"file": ("d.png", b"x", "image/png")}, headers=auth(STRANGER))
    assert media.json()["url"].startswith(f"https://img/{root}/drafts/{draft_id}/media/")


def test_scan_flags_survive_review_edits(client, monkeypatch) -> None:
    async def fake_scan(urls, source_locale):
        menu = MENU.model_dump()
        menu["categories"][0]["items"][0] |= {"page": 1, "flags": ["price_unclear"]}
        return {**menu, "failed_pages": [2]}

    monkeypatch.setattr(ob, "scan_menu", fake_scan)
    d = _draft(client).json()
    _upload(client, d["id"])
    menu = _parse_and_wait(client, d["id"])["parsed_menu"]
    r = client.patch(f"/api/onboarding/drafts/{d['id']}", headers=auth(STRANGER), json={"parsed_menu": menu})
    assert r.status_code == 200, r.text
    saved = r.json()["parsed_menu"]
    assert saved["failed_pages"] == [2]
    assert saved["categories"][0]["items"][0]["flags"] == ["price_unclear"]


def test_scan_with_no_dishes_is_refunded(client, fake_db, monkeypatch) -> None:
    async def fake_scan(urls, source_locale):
        raise ob.EmptyScanError("nothing")

    monkeypatch.setattr(ob, "scan_menu", fake_scan)
    d = _draft(client).json()
    _upload(client, d["id"])
    done = _parse_and_wait(client, d["id"])
    assert done["status"] == "failed" and done["error"] == "parse_empty"
    assert not [e for e in fake_db.tables.get("usage_events", []) if e["kind"] == "parse"]


@pytest.mark.parametrize(
    ("cap", "reason"),
    [("PARSES_PER_IP_PER_DAY", "ip_parse_limit"), ("FAILED_SCANS_PER_ACCOUNT_PER_DAY", "daily_parse_limit")],
)
def test_empty_scans_are_free_of_the_plan_but_still_capped(client, fake_db, monkeypatch, cap, reason) -> None:
    calls = []

    async def fake_scan(urls, source_locale):
        calls.append(urls)
        raise ob.EmptyScanError("nothing")

    monkeypatch.setattr(ob, "scan_menu", fake_scan)
    monkeypatch.setattr(q, cap, 3)
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    for _ in range(3):  # more than the free plan's two scans
        assert _parse_and_wait(client, draft_id)["error"] == "parse_empty"
    r = _parse_and_wait(client, draft_id)
    assert r.status_code == 429 and r.json()["detail"]["reason"] == reason
    assert len(calls) == 3
    assert client.get("/api/onboarding/status", headers=auth(STRANGER)).json()["parses_used"] == 0
