"""The double-read menu scan. OpenAI is always mocked."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from services import menu_ocr
from services.menu_ocr import EmptyScanError, Recheck, ScanPage


def page(*items: tuple[str, float | None], category: str = "Mains", unreadable: bool = False) -> ScanPage:
    return ScanPage.model_validate(
        {
            "has_unreadable_parts": unreadable,
            "categories": [
                {"name": category, "items": [{"original_name": n, "name": n, "price": p} for n, p in items]}
            ],
        }
    )


def recheck(*answers: tuple[bool, str, float | None]) -> Recheck:
    return Recheck.model_validate(
        {"items": [{"id": i, "found": f, "original_name": n, "price": p} for i, (f, n, p) in enumerate(answers)]}
    )


class _FakeOpenAI:
    """Each image URL has a queue of answers; an exception in the queue is raised."""

    script: dict[str, list[Any]] = {}
    calls: list[tuple[str, str]] = []

    def __init__(self, **_k: Any) -> None:
        self.beta = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=self._parse)))

    async def _parse(self, *, model: str, messages: list[dict[str, Any]], response_format: type) -> Any:
        url = messages[1]["content"][1]["image_url"]["url"]
        type(self).calls.append((model, response_format.__name__))
        answer = type(self).script[url].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=answer))])


@pytest.fixture
def gpt(monkeypatch: pytest.MonkeyPatch) -> type[_FakeOpenAI]:
    _FakeOpenAI.script, _FakeOpenAI.calls = {}, []
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.delenv("OCR_MODEL", raising=False)
    monkeypatch.delenv("OCR_FALLBACK_MODEL", raising=False)
    monkeypatch.setattr(menu_ocr, "AsyncOpenAI", _FakeOpenAI)
    return _FakeOpenAI


def scan(*urls: str) -> dict[str, Any]:
    return asyncio.run(menu_ocr.scan_menu(list(urls), "en"))


def dishes(menu: dict[str, Any]) -> list[tuple[str, float, list[str]]]:
    return [(i["name"], i["base_price"], i["flags"]) for c in menu["categories"] for i in c["items"]]


def test_two_agreeing_reads_need_no_third(gpt) -> None:
    gpt.script = {"a": [page(("Shakshuka", 42)), page(("shakshuka ", 42))]}
    assert dishes(scan("a")) == [("Shakshuka", 42, [])]
    assert gpt.calls == [("gpt-6.2-sol", "ScanPage")] * 2


def test_third_read_settles_a_price_dispute(gpt) -> None:
    gpt.script = {"a": [page(("Shakshuka", 42)), page(("Shakshuka", 47)), recheck((True, "Shakshuka", 47))]}
    assert dishes(scan("a")) == [("Shakshuka", 47, [])]
    assert gpt.calls[-1] == ("gpt-6.2-sol", "Recheck")


@pytest.mark.parametrize("third", [recheck((True, "Shakshuka", 49)), recheck((True, "Shakshuka", None)), RuntimeError("down")])
def test_unresolved_price_is_flagged(gpt, third) -> None:
    answers = [page(("Shakshuka", 42)), page(("Shakshuka", 47)), third]
    if isinstance(third, Exception):
        answers.append(third)  # the fallback model fails too
    gpt.script = {"a": answers}
    assert dishes(scan("a")) == [("Shakshuka", 42, ["price_unclear"])]


def test_dish_seen_once_is_kept_and_flagged_unless_confirmed(gpt) -> None:
    gpt.script = {"a": [page(("Hummus", 30)), page(("Hummus", 30), ("Falafel", 28)), recheck((False, "", None))]}
    assert dishes(scan("a")) == [("Hummus", 30, []), ("Falafel", 28, ["single_read"])]
    gpt.script = {"a": [page(("Hummus", 30)), page(("Hummus", 30), ("Falafel", 28)), recheck((True, "Falafel", 28))]}
    assert dishes(scan("a")) == [("Hummus", 30, []), ("Falafel", 28, [])]


def test_missing_and_odd_prices_are_flagged_not_guessed(gpt) -> None:
    read = page(("A", 40), ("B", 42), ("C", 420), ("Catch of the day", None))
    gpt.script = {"a": [read, read]}
    assert dishes(scan("a"))[2:] == [("C", 420, ["price_outlier"]), ("Catch of the day", 0, ["price_missing"])]


def test_failed_and_unclear_pages_are_reported(gpt) -> None:
    ok = page(("Soup", 20), unreadable=True)
    down = RuntimeError("down")
    gpt.script = {"a": [ok, ok], "b": [down] * 4}
    menu = scan("a", "b")
    assert menu["failed_pages"] == [2] and menu["unclear_pages"] == [1]
    assert dishes(menu) == [("Soup", 20, [])]


def test_fallback_model_is_used_when_the_main_one_fails(gpt) -> None:
    read = page(("Soup", 20))
    gpt.script = {"a": [RuntimeError("model not found"), read, RuntimeError("model not found"), read]}
    assert dishes(scan("a")) == [("Soup", 20, [])]
    assert [m for m, _ in gpt.calls].count("gpt-4o") == 2


def test_pages_join_the_same_category_and_drop_overlap(gpt) -> None:
    first, second = page(("Soup", 20), ("Salad", 30)), page(("Salad", 30), ("Pasta", 50))
    gpt.script = {"a": [first, first], "b": [second, second]}
    menu = scan("a", "b")
    assert len(menu["categories"]) == 1
    assert [(i["name"], i["page"]) for i in menu["categories"][0]["items"]] == [("Soup", 1), ("Salad", 1), ("Pasta", 2)]


def test_no_dishes_is_an_error(gpt) -> None:
    empty = ScanPage()
    gpt.script = {"a": [empty, empty]}
    with pytest.raises(EmptyScanError):
        scan("a")


@pytest.mark.parametrize(
    ("third", "expected"),
    [
        ("Shakshouka green", ("Shakshouka green", 42, [])),
        ("Shakshuka green", ("Shakshuka green", 42, [])),
        ("Something else", ("Shakshuka green", 42, ["name_unclear"])),
    ],
)
def test_third_read_settles_or_flags_a_name_dispute(gpt, third, expected) -> None:
    gpt.script = {
        "a": [page(("Shakshuka green", 42)), page(("Shakshouka green", 42)), recheck((True, third, 42))]
    }
    assert dishes(scan("a")) == [expected]


def test_page_with_only_one_good_read_is_flagged(gpt) -> None:
    down = RuntimeError("down")
    # first read fails on both models, the second read works
    gpt.script = {"a": [down, page(("Soup", 20)), down]}
    assert dishes(scan("a")) == [("Soup", 20, ["single_read"])]


def test_one_dish_with_two_prices_is_flagged(gpt) -> None:
    read = page(("Soup", 20), ("Soup", 25))
    gpt.script = {"a": [read, read]}
    assert dishes(scan("a")) == [("Soup", 20, ["duplicate"]), ("Soup", 25, ["duplicate"])]


def test_scan_writes_a_summary_to_the_server_log(gpt, caplog) -> None:
    gpt.script = {"a": [page(("Soup", 20)), page(("Soup", 25)), recheck((True, "Soup", None))]}
    with caplog.at_level("INFO", logger="uvicorn.error.menu_ocr"):
        scan("a")
    assert "reads differ on 1 of 1 dishes" in caplog.text
    assert "pages=1 failed=[] unclear=[] dishes=1 flagged=1 flags={'price_unclear': 1}" in caplog.text
    assert "calls={'gpt-6.2-sol': 3}" in caplog.text
