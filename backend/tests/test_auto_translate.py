"""Auto-translate: Pro-and-up gate, shared daily cap, "translate what's missing"."""

from __future__ import annotations

from api.routes import owner as owner_routes
from core.features import PLAN_LIMITS, can_auto_translate, clean_limit_overrides
from db.stores import plan_limits
from tests.conftest import OWNER_A, auth
from tests.test_owner_menus import _plan

H = auth(OWNER_A)


async def _fake_translate(menu, source, target):
    out = menu.model_copy(deep=True)
    for c in out.categories:
        for i in c.items:
            i.name = f"{target}:{i.name}"
            i.description = f"{target}:{i.description}" if i.description else None
    return out


def _use_fake(monkeypatch):
    plan_limits.reset_cache()
    monkeypatch.setattr(owner_routes, "translate_source_menu", _fake_translate)


def _body(**kw):
    return {"target_locale": "fr", "categories": [{"id": "c1", "name": "Mains"}],
            "items": [{"id": "i1", "name": "Schnitzel", "description": "Crispy"}], **kw}


def test_gate_helper() -> None:
    assert not can_auto_translate("free") and not can_auto_translate("starter")
    assert can_auto_translate("pro") and can_auto_translate("enterprise")


def test_translations_cap_is_a_default_and_editable() -> None:
    assert all("max_translations" in v for v in PLAN_LIMITS.values())
    assert clean_limit_overrides({"pro": {"max_translations": 40}}) == {"pro": {"max_translations": 40}}


def test_free_plan_cannot_bulk_translate(client, fake_db, monkeypatch) -> None:
    _use_fake(monkeypatch)
    _plan(fake_db, "rest-A", "free")
    r = client.post("/api/owner/alpha/translate-missing", json=_body(), headers=H)
    assert r.status_code == 403


def test_pro_plan_translates_what_is_sent(client, fake_db, monkeypatch) -> None:
    _use_fake(monkeypatch)
    _plan(fake_db, "rest-A", "pro")
    r = client.post("/api/owner/alpha/translate-missing", json=_body(), headers=H)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["categories"][0]["id"] == "c1" and data["categories"][0]["name"].startswith("fr:")
    assert data["items"][0] == {"id": "i1", "name": "fr:Schnitzel", "description": "fr:Crispy"}


def test_daily_cap_counts_texts_and_refuses_over_the_limit(client, fake_db, monkeypatch) -> None:
    _use_fake(monkeypatch)
    monkeypatch.setitem(PLAN_LIMITS["pro"], "max_translations", 3)
    _plan(fake_db, "rest-A", "pro")
    assert client.post("/api/owner/alpha/translate-missing", json=_body(), headers=H).status_code == 200  # 2 of 3
    over = client.post("/api/owner/alpha/translate-missing", json=_body(), headers=H)  # would be 4 of 3
    assert over.status_code == 429
    one = {"target_locale": "fr", "categories": [], "items": [{"id": "i9", "name": "Soup"}]}
    assert client.post("/api/owner/alpha/translate-missing", json=one, headers=H).status_code == 200  # 3 of 3


def test_failed_translation_is_refunded(client, fake_db, monkeypatch) -> None:
    plan_limits.reset_cache()

    async def boom(menu, source, target):
        raise RuntimeError("down")

    monkeypatch.setattr(owner_routes, "translate_source_menu", boom)
    _plan(fake_db, "rest-A", "pro")
    assert client.post("/api/owner/alpha/translate-missing", json=_body(), headers=H).status_code == 502
    events = [e for e in fake_db.tables.get("usage_events", []) if str(e.get("kind", "")).startswith("translate:")]
    assert events == []


def test_dish_translate_is_gated_and_counted(client, fake_db, monkeypatch) -> None:
    plan_limits.reset_cache()

    async def fake_item(*, name, description, target_locale):
        from models.schemas import MenuItemTranslationResult
        return MenuItemTranslationResult(name=f"{target_locale}:{name}", description="")

    monkeypatch.setattr(owner_routes, "translate_menu_item_fields", fake_item)
    body = {"name": "Schnitzel", "description": "", "target_locale": "fr"}
    _plan(fake_db, "rest-A", "starter")
    assert client.post("/api/owner/alpha/translate", json=body, headers=H).status_code == 403
    _plan(fake_db, "rest-A", "pro")
    r = client.post("/api/owner/alpha/translate", json=body, headers=H)
    assert r.status_code == 200 and r.json()["name"] == "fr:Schnitzel"
    used = [e for e in fake_db.tables.get("usage_events", []) if e["kind"].startswith("translate:")]
    assert len(used) == 1


def test_target_must_differ_from_default(client, fake_db, monkeypatch) -> None:
    _use_fake(monkeypatch)
    _plan(fake_db, "rest-A", "pro")
    r = client.post("/api/owner/alpha/translate-missing", json=_body(target_locale="xx"), headers=H)
    assert r.status_code == 400
