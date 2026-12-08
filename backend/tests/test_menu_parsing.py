"""Menu photo -> structured menu -> restaurant. OpenAI is always mocked."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from models.schemas import ParsedMenu
from services import ai_service
from tests.conftest import OWNER_A, SUPER, auth


class _FakeOpenAI:
    """Replaces AsyncOpenAI; `parsed` is what GPT 'returned'."""

    parsed: object = None
    calls: list[dict] = []

    def __init__(self, **_k) -> None:
        self.beta = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=self._parse)))

    async def _parse(self, **kwargs):
        type(self).calls.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=type(self).parsed))])


@pytest.fixture
def gpt(monkeypatch):
    _FakeOpenAI.calls = []
    _FakeOpenAI.parsed = None
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(ai_service, "AsyncOpenAI", _FakeOpenAI)
    return _FakeOpenAI


MENU = ParsedMenu.model_validate(
    {
        "categories": [
            {
                "name_he": "עיקריות",
                "name_en": "Mains",
                "items": [{"name_he": "שניצל", "name_en": "Schnitzel", "base_price": 55.5}],
            }
        ]
    }
)


# --- ai_service -------------------------------------------------------------------


def test_parse_returns_gpt_result_and_sends_all_images(gpt) -> None:
    gpt.parsed = MENU
    result = asyncio.run(ai_service.parse_menu_images(["data:image/jpeg;base64,AA", "data:image/jpeg;base64,BB"]))
    assert result == MENU
    content = gpt.calls[0]["messages"][1]["content"]
    assert [b["type"] for b in content] == ["text", "image_url", "image_url"]
    assert "multiple photos" in content[0]["text"]


def test_parse_single_image_uses_single_prompt(gpt) -> None:
    gpt.parsed = MENU
    asyncio.run(ai_service.parse_menu_image("data:image/jpeg;base64,AA"))
    assert "multiple photos" not in gpt.calls[0]["messages"][1]["content"][0]["text"]


def test_parse_without_images_is_rejected_before_calling_gpt(gpt) -> None:
    with pytest.raises(ValueError):
        asyncio.run(ai_service.parse_menu_images([]))
    assert gpt.calls == []


def test_parse_without_api_key_fails_clearly(gpt, monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        asyncio.run(ai_service.parse_menu_images(["data:image/jpeg;base64,AA"]))


def test_unparseable_gpt_response_raises(gpt) -> None:
    gpt.parsed = None  # SDK returns parsed=None when output does not match the schema
    with pytest.raises(RuntimeError, match="Failed to parse"):
        asyncio.run(ai_service.parse_menu_images(["data:image/jpeg;base64,AA"]))


# --- the schema GPT output must satisfy --------------------------------------------


def test_empty_menu_is_valid_schema() -> None:
    assert ParsedMenu.model_validate({}).categories == []
    assert ParsedMenu.model_validate({"categories": []}).categories == []


def test_item_without_price_is_rejected_by_schema() -> None:
    bad = {"categories": [{"name_he": "a", "name_en": "a", "items": [{"name_he": "x", "name_en": "x"}]}]}
    with pytest.raises(ValidationError):
        ParsedMenu.model_validate(bad)


@pytest.mark.parametrize("price", ["₪12", "twelve", None])
def test_non_numeric_price_is_rejected_by_schema(price) -> None:
    bad = {"categories": [{"name_he": "a", "name_en": "a", "items": [{"name_he": "x", "name_en": "x", "base_price": price}]}]}
    with pytest.raises(ValidationError):
        ParsedMenu.model_validate(bad)


def test_numeric_string_price_is_coerced() -> None:
    ok = {"categories": [{"name_he": "a", "name_en": "a", "items": [{"name_he": "x", "name_en": "x", "base_price": "12.5"}]}]}
    assert ParsedMenu.model_validate(ok).categories[0].items[0].base_price == 12.5


# --- /magic-parse routes -----------------------------------------------------------


def test_magic_parse_route_returns_parsed_menu(client, gpt) -> None:
    gpt.parsed = MENU
    r = client.post(
        "/api/superadmin/magic-parse",
        files={"file": ("m.jpg", b"\xff\xd8fake", "image/jpeg")},
        headers=auth(SUPER),
    )
    assert r.status_code == 200
    assert r.json()["categories"][0]["items"][0]["base_price"] == 55.5


def test_magic_parse_rejects_empty_file_without_calling_gpt(client, gpt) -> None:
    r = client.post(
        "/api/superadmin/magic-parse",
        files={"file": ("m.jpg", b"", "image/jpeg")},
        headers=auth(SUPER),
    )
    assert r.status_code == 400
    assert gpt.calls == []


def test_magic_parse_gpt_failure_is_a_clean_500(client, gpt) -> None:
    gpt.parsed = None
    r = client.post(
        "/api/superadmin/magic-parse",
        files={"file": ("m.jpg", b"\xff\xd8fake", "image/jpeg")},
        headers=auth(SUPER),
    )
    assert r.status_code == 500
    assert r.json() == {"detail": "Internal server error"}  # no internals leaked


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ([("files", ("a.pdf", b"%PDF", "application/pdf")), ("files", ("b.jpg", b"x", "image/jpeg"))], "not both"),
        ([("files", ("a.pdf", b"%PDF", "application/pdf")), ("files", ("b.pdf", b"%PDF", "application/pdf"))], "one PDF"),
        ([("files", (f"{i}.jpg", b"x", "image/jpeg")) for i in range(8)], "Maximum 7"),
        ([("files", ("a.txt", b"x", "text/plain"))], "must be images"),
        ([("files", ("a.pdf", b"not really a pdf", "application/pdf"))], "Could not open PDF"),
    ],
    ids=["pdf+image", "two-pdfs", "too-many-images", "non-image", "corrupt-pdf"],
)
def test_magic_parse_batch_rejects_bad_uploads(client, gpt, files, expected) -> None:
    r = client.post("/api/superadmin/magic-parse-batch", files=files, headers=auth(SUPER))
    assert r.status_code == 400
    assert expected in r.json()["detail"]
    assert gpt.calls == []


def test_magic_parse_batch_accepts_images(client, gpt) -> None:
    gpt.parsed = MENU
    files = [("files", (f"{i}.jpg", b"x", "image/jpeg")) for i in range(3)]
    r = client.post("/api/superadmin/magic-parse-batch", files=files, headers=auth(SUPER))
    assert r.status_code == 200
    assert len(gpt.calls[0]["messages"][1]["content"]) == 4  # text + 3 images


# --- saving a parsed menu as a restaurant (import + onboard) -----------------------

IMPORT_ENDPOINTS = ["/api/superadmin/restaurants/import", "/api/superadmin/restaurants/onboard"]


def _payload(categories, slug="new-place"):
    return {"restaurant_name": "New Place", "restaurant_slug": slug, "categories": categories}


def _cat(name_he="עיקריות", items=None):
    return {"name_he": name_he, "name_en": "Mains", "items": items if items is not None else []}


def _item(name_he="שניצל", price=55.5):
    return {"name_he": name_he, "name_en": "Schnitzel", "base_price": price}


@pytest.mark.parametrize("url", IMPORT_ENDPOINTS)
def test_save_menu_creates_restaurant_categories_and_items(client, fake_db, url) -> None:
    r = client.post(url, json=_payload([_cat(items=[_item(), _item("חומוס", 30)])]), headers=auth(SUPER))
    assert r.status_code == 200, r.text
    rest = next(x for x in fake_db.tables["restaurants"] if x["slug"] == "new-place")
    items = [i for i in fake_db.tables["menu_items"] if i["restaurant_id"] == rest["id"]]
    assert sorted(i["base_price"] for i in items) == [30.0, 55.5]
    assert items[0]["translations"]["en"]["name"]


@pytest.mark.parametrize("url", IMPORT_ENDPOINTS)
def test_save_empty_menu_creates_restaurant_with_no_items(client, fake_db, url) -> None:
    r = client.post(url, json=_payload([]), headers=auth(SUPER))
    assert r.status_code == 200, r.text
    assert any(x["slug"] == "new-place" for x in fake_db.tables["restaurants"])
    assert not any(i["name"] == "שניצל" for i in fake_db.tables.get("menu_items", []))


@pytest.mark.parametrize("url", IMPORT_ENDPOINTS)
def test_save_menu_skips_nameless_categories_and_items(client, fake_db, url) -> None:
    cats = [_cat(name_he="  ", items=[_item()]), _cat(items=[_item(name_he=" "), _item("ok")])]
    r = client.post(url, json=_payload(cats), headers=auth(SUPER))
    assert r.status_code == 200, r.text
    new_menu = [m for m in fake_db.tables["menus"] if m["id"] not in ("menu-A", "menu-B")][0]
    cats_saved = [c for c in fake_db.tables["categories"] if c["menu_id"] == new_menu["id"]]
    assert len(cats_saved) == 1
    assert [i["name"] for i in fake_db.tables["menu_items"] if i["menu_id"] == new_menu["id"]] == ["ok"]


@pytest.mark.parametrize("url", IMPORT_ENDPOINTS)
def test_save_menu_rejects_item_without_price(client, url) -> None:
    bad = [_cat(items=[{"name_he": "x", "name_en": "x"}])]
    assert client.post(url, json=_payload(bad), headers=auth(SUPER)).status_code in (400, 422)


@pytest.mark.parametrize("url", IMPORT_ENDPOINTS)
def test_save_menu_rejects_duplicate_slug(client, fake_db, url) -> None:
    before = len(fake_db.tables["restaurants"])
    r = client.post(url, json=_payload([], slug="alpha"), headers=auth(SUPER))
    assert r.status_code in (400, 409)
    assert len(fake_db.tables["restaurants"]) == before


@pytest.mark.parametrize("url", IMPORT_ENDPOINTS)
def test_owner_cannot_create_restaurants(client, fake_db, url) -> None:
    before = len(fake_db.tables["restaurants"])
    assert client.post(url, json=_payload([]), headers=auth(OWNER_A)).status_code == 403
    assert len(fake_db.tables["restaurants"]) == before
