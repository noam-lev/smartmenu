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
    efforts: list[tuple[str, str | None]] = []

    def __init__(self, **_k: Any) -> None:
        self.beta = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=self._parse)))

    async def _parse(self, *, model: str, messages: list[dict[str, Any]], response_format: type, **extra: Any) -> Any:
        url = messages[1]["content"][1]["image_url"]["url"]
        type(self).calls.append((model, response_format.__name__))
        type(self).efforts.append((model, extra.get("reasoning_effort")))
        answer = type(self).script[url].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=answer))])


@pytest.fixture
def gpt(monkeypatch: pytest.MonkeyPatch) -> type[_FakeOpenAI]:
    _FakeOpenAI.script, _FakeOpenAI.calls, _FakeOpenAI.efforts = {}, [], []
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


def sections(*parts: tuple[str, list[tuple[str, float]]]) -> ScanPage:
    return ScanPage.model_validate(
        {
            "categories": [
                {"name": name, "items": [{"original_name": n, "name": n, "price": p} for n, p in items]}
                for name, items in parts
            ]
        }
    )


def test_a_dish_seen_once_stays_in_its_place_and_section(gpt) -> None:
    first = sections(("Breakfast", [("Hummus", 25), ("Labneh", 15)]), ("Meat", [("Kebab", 40)]))
    second = sections(("Breakfasts", [("Hummus", 25), ("Omelette", 20), ("Labneh", 15)]), ("Meat", [("Kebab", 40)]))
    gpt.script = {"a": [first, second, recheck((False, "", None))]}
    menu = scan("a")
    assert [(c["name"], [i["name"] for i in c["items"]]) for c in menu["categories"]] == [
        ("Breakfast", ["Hummus", "Omelette", "Labneh"]),
        ("Meat", ["Kebab"]),
    ]


def test_a_badly_misread_name_is_one_marked_line_not_two_dishes(gpt) -> None:
    first = page(("Hummus", 25), ("Mulukhiyah", 15), ("Soup", 15))
    second = page(("Hummus", 25), ("Molokhia", 15), ("Soup", 15))
    gpt.script = {"a": [first, second, recheck((True, "Molokhia", 15))]}
    assert dishes(scan("a")) == [
        ("Hummus", 25, []),
        ("Molokhia", 15, ["name_unclear"]),
        ("Soup", 15, []),
    ]


def test_reasoning_effort_is_sent_only_to_the_main_model(gpt, monkeypatch) -> None:
    monkeypatch.setenv("OCR_REASONING_EFFORT", "low")
    read = page(("Soup", 20))
    gpt.script = {"a": [RuntimeError("bad"), read, RuntimeError("bad"), read]}
    scan("a")
    assert sorted(gpt.efforts) == [("gpt-4o", None), ("gpt-4o", None), ("gpt-6.2-sol", "low"), ("gpt-6.2-sol", "low")]


def sized(name: str, *sizes: tuple[str, float | None]) -> ScanPage:
    return ScanPage.model_validate({"categories": [{"name": "Bakery", "items": [{
        "original_name": name, "name": name, "sizes": [{"name": s, "price": p} for s, p in sizes]}]}]})


def test_a_dish_with_sizes_is_one_dish_priced_from_the_smallest(gpt) -> None:
    gpt.script = {"a": [sized("Bureka", ("Large", 18), ("Small", 10))] * 2}
    (item,) = scan("a")["categories"][0]["items"]
    assert (item["base_price"], item["flags"]) == (10, [])
    assert [(s["name"], s["price"]) for s in item["sizes"]] == [("Small", 10), ("Large", 18)]


def test_third_read_settles_a_size_price_dispute(gpt) -> None:
    third = Recheck.model_validate({"items": [{"id": 0, "found": True, "original_name": "Bureka", "sizes": [
        {"name": "S", "price": 10}, {"name": "L", "price": 19}]}]})
    gpt.script = {"a": [sized("Bureka", ("Small", 10), ("Large", 18)), sized("Bureka", ("Small", 10), ("Large", 19)), third]}
    (item,) = scan("a")["categories"][0]["items"]
    assert item["flags"] == []
    assert [(s["name"], s["price"]) for s in item["sizes"]] == [("Small", 10), ("Large", 19)]


def test_a_size_without_a_price_is_flagged(gpt) -> None:
    gpt.script = {"a": [sized("Bureka", ("Small", 10), ("Large", None))] * 2}
    (item,) = scan("a")["categories"][0]["items"]
    assert (item["base_price"], item["flags"]) == (10, ["price_missing"])
