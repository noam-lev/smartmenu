"""Menu photos -> draft menu, double-checked.

Every page is read twice by the same model. Code compares the two reads; only what they disagree
on is read a third time. Whatever stays unresolved is flagged on the item, so the owner checks a
few marked dishes instead of the whole menu. A missing or unreadable price stays empty (0 in the
draft) and is flagged; it is never guessed.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, TypeVar

from openai import AsyncOpenAI
from pydantic import BaseModel, Field

from models.schemas import MAX_ITEM_SIZES
from services.ai_service import _LOCALE_LABELS

# Under uvicorn's logger so that INFO lines reach the server log (the app sets up no other).
logger = logging.getLogger("uvicorn.error.menu_ocr")

DEFAULT_MODEL = "gpt-6.2-sol"
# Used when a call to the main model fails (outage, model not enabled for the key, ...).
DEFAULT_FALLBACK_MODEL = "gpt-4o"
CALL_TIMEOUT_SECONDS = 120
SCAN_TIMEOUT_SECONDS = 540
MAX_CONCURRENT_CALLS = 6
NAME_MATCH_RATIO = 0.8
SAME_LINE_RATIO = 0.5
OUTLIER_FACTOR = 5


class EmptyScanError(RuntimeError):
    """The photos were read but no dishes came out of them."""


class ScanSize(BaseModel):
    name: str
    price: float | None = None


class ScanItem(BaseModel):
    original_name: str
    name: str
    description: str | None = None
    price: float | None = None
    sizes: list[ScanSize] = Field(default_factory=list)


class ScanCategory(BaseModel):
    name: str
    items: list[ScanItem] = Field(default_factory=list)


class ScanPage(BaseModel):
    categories: list[ScanCategory] = Field(default_factory=list)
    has_unreadable_parts: bool = False


class RecheckItem(BaseModel):
    id: int
    found: bool
    original_name: str | None = None
    price: float | None = None
    sizes: list[ScanSize] = Field(default_factory=list)


class Recheck(BaseModel):
    items: list[RecheckItem] = Field(default_factory=list)


_READ_PROMPT = (
    "You read one photographed page of a restaurant menu and return its sections and dishes.\n"
    "- A category is a section header, never a dish line. Do not create empty categories.\n"
    "- If a section header is covered or unreadable, use an empty name. Never write a placeholder.\n"
    "- `original_name`: the dish name exactly as printed. If the menu prints it in two languages, "
    "use the first one.\n"
    "- `name`, `description` and category names: in {language}. Translate if the menu uses another "
    "language, keeping well-known dish names (Shakshuka, Hummus, Schnitzel) in their original form. "
    "`description` is null when the menu gives none.\n"
    "- `price`: the number printed for the dish, without a currency symbol. If no price is printed "
    "or you cannot read it with certainty, return null. Never guess.\n"
    "- When one price is printed for a whole group of dishes, give it to each of them.\n"
    "- One dish offered in several sizes or portions at different prices (small/large, S/M/L, glass/bottle, "
    "half/whole, 100g/200g) is ONE item with `sizes`, never one item per size. This holds however it is "
    "printed: two prices on the dish's line, price columns under size headings, or separate lines that differ "
    "only in the size word. Leave the size out of `name` and `original_name`, and set the item's `price` to null.\n"
    "- Each entry of `sizes` has `name` (the size as the menu labels it, in {language}; if prices are printed "
    "with no labels, name them Small, Large, or Small, Medium, Large by rising price, in {language}) and "
    "`price`, from the smallest to the largest. A section's column headings apply to every dish under them; "
    "a dish with only one price there has no `sizes`.\n"
    "- A dish with a single price has an empty `sizes`. Paid extras and different fillings or flavours are "
    "not sizes.\n"
    "- Set `has_unreadable_parts` to true when part of the page is too blurry, dark, cut off or "
    "covered to read.\n"
    "- Do not invent dishes. A page without dishes returns no categories."
)

_RECHECK_PROMPT = (
    "You are given one photographed menu page and a list of dishes to look up on it. For each id, "
    "look at the page carefully and report `found` (is this dish printed on the page), "
    "`original_name` (its name exactly as printed) and `price` (the number printed for it, or null "
    "if there is none or you cannot read it with certainty). For a dish printed in several sizes, "
    "leave `price` null and list each size and its price in `sizes`. Never guess."
)


@dataclass
class _Item:
    category: str
    data: ScanItem
    other: ScanItem | None = None
    flags: list[str] = field(default_factory=list)


_T = TypeVar("_T", bound=BaseModel)


class _Reader:
    def __init__(self) -> None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        self.client = AsyncOpenAI(api_key=api_key, timeout=CALL_TIMEOUT_SECONDS, max_retries=1)
        self.model = os.getenv("OCR_MODEL", "").strip() or DEFAULT_MODEL
        self.fallback = os.getenv("OCR_FALLBACK_MODEL", "").strip() or DEFAULT_FALLBACK_MODEL
        # How long the main model thinks ("low" is faster). Unset keeps the model's default.
        self.effort = os.getenv("OCR_REASONING_EFFORT", "").strip()
        self.slots = asyncio.Semaphore(MAX_CONCURRENT_CALLS)
        self.answered: Counter[str] = Counter()  # successful calls per model

    async def ask(self, system: str, text: str, image_url: str, schema: type[_T]) -> _T:
        messages = [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": text},
                    {"type": "image_url", "image_url": {"url": image_url, "detail": "high"}},
                ],
            },
        ]
        async with self.slots:
            try:
                return await self._call(self.model, messages, schema)
            except Exception:
                if self.fallback == self.model:
                    raise
                logger.exception("Menu read with %s failed; using %s", self.model, self.fallback)
                return await self._call(self.fallback, messages, schema)

    async def _call(self, model: str, messages: list[dict[str, Any]], schema: type[_T]) -> _T:
        extra: dict[str, Any] = {}
        if self.effort and model == self.model:
            extra["reasoning_effort"] = self.effort
        completion = await self.client.beta.chat.completions.parse(
            model=model, messages=messages, response_format=schema, **extra
        )
        parsed = completion.choices[0].message.parsed
        if parsed is None:
            raise RuntimeError("Failed to parse the menu reading response.")
        self.answered[model] += 1
        return parsed


def _norm(text: str | None) -> str:
    """For comparing names: no case, niqqud/accents, punctuation or extra spaces."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", plain.casefold()).split())


def _price(value: float | None) -> float | None:
    return round(value, 2) if value is not None and value > 0 else None


def _prices(item: ScanItem | RecheckItem) -> float | None | tuple[float | None, ...]:
    """What two reads must agree on: the price, or the price of every size."""
    if len(item.sizes) > 1:
        return tuple(sorted((_price(s.price) for s in item.sizes), key=lambda p: p or 0))
    return _price(item.sizes[0].price if item.sizes else item.price)


def _with_prices(item: ScanItem, source: ScanItem | RecheckItem) -> ScanItem:
    """`item` with the prices of `source`, keeping this read's size names when the count matches."""
    if len(source.sizes) > 1:
        sizes = sorted(source.sizes, key=lambda s: _price(s.price) or 0)
        mine = sorted(item.sizes, key=lambda s: _price(s.price) or 0)
        if len(mine) == len(sizes):
            sizes = [ScanSize(name=m.name, price=s.price) for m, s in zip(mine, sizes, strict=True)]
        return item.model_copy(update={"price": None, "sizes": sizes})
    return item.model_copy(update={"price": _prices(source), "sizes": []})


def _flat(page: ScanPage) -> list[_Item]:
    return [
        _Item(category=cat.name.strip(), data=item)
        for cat in page.categories
        for item in cat.items
        if item.name.strip() or item.original_name.strip()
    ]


def _pair(first: list[_Item], second: list[_Item]) -> list[_Item]:
    """Match the two reads dish by dish, keeping the order of the page.

    A dish only one read saw is kept, marked, and placed where that read saw it."""
    partner: dict[int, int] = {}  # index in `second` -> index in `first`
    names = [_norm(item.data.original_name) for item in second]

    def similarity(i: int, j: int) -> float:
        return SequenceMatcher(None, _norm(first[i].data.original_name), names[j]).ratio()

    def take(i: int, ratio_needed: float) -> None:
        best, best_score = None, (0.0, False)
        for j, candidate in enumerate(second):
            if j in partner:
                continue
            score = (similarity(i, j), _prices(candidate.data) == _prices(first[i].data))
            if score[0] >= ratio_needed and score > best_score:
                best, best_score = j, score
        if best is not None:
            partner[best] = i
            first[i].other = second[best].data

    for i in range(len(first)):  # exact names first, so a near-miss cannot steal another's partner
        take(i, 1.0)
    for i, item in enumerate(first):
        if item.other is None:
            take(i, NAME_MATCH_RATIO)

    # A name misread badly enough to miss the match above still sits on the same line: after the
    # same dish, with the same price. Show it once; it stays marked whatever the third read says.
    def slot_of_second(j: int) -> int:
        return next((partner[k] for k in range(j - 1, -1, -1) if k in partner), -1)

    slots = {j: slot_of_second(j) for j in range(len(second)) if j not in partner}
    slot = -1
    for i, item in enumerate(first):
        if item.other is not None:
            slot = i
            continue
        price = _prices(item.data)
        for j, its_slot in slots.items():
            if (
                j not in partner
                and its_slot == slot
                and price is not None
                and _prices(second[j].data) == price
                and similarity(i, j) >= SAME_LINE_RATIO
            ):
                partner[j] = i
                item.other = second[j].data
                item.flags.append("name_unclear")
                break

    # The reads may name a section differently; a dish seen once joins the first read's name for it.
    votes: dict[str, Counter[str]] = {}
    for j, i in partner.items():
        votes.setdefault(_norm(second[j].category), Counter())[first[i].category] += 1
    after: dict[int, list[_Item]] = {}  # extra dishes, by the `first` index they follow
    anchor = -1
    for j, item in enumerate(second):
        if j in partner:
            anchor = partner[j]
            continue
        section = votes.get(_norm(item.category))
        if section:
            item.category = section.most_common(1)[0][0]
        after.setdefault(anchor, []).append(item)

    merged = list(after.get(-1, []))
    for i, item in enumerate(first):
        merged.append(item)
        merged.extend(after.get(i, []))
    return merged


def _disputes(item: _Item) -> set[str]:
    if item.other is None:
        return {"single_read"}
    found: set[str] = set()
    if _prices(item.data) != _prices(item.other):
        found.add("price_unclear")
    if _norm(item.data.original_name) != _norm(item.other.original_name):
        found.add("name_unclear")
    return found


def _settle(item: _Item, disputed: set[str], answer: RecheckItem | None) -> None:
    """Apply the third read: it can side with one of the first two, otherwise the flag stays."""
    if answer is None or not answer.found:
        item.flags.extend(sorted(disputed - set(item.flags)))
        return
    price = _prices(answer)
    if "single_read" in disputed:
        if price != _prices(item.data):
            item.flags.append("single_read")
        return
    assert item.other is not None
    if "name_unclear" in disputed:
        seen = _norm(answer.original_name)
        if seen == _norm(item.other.original_name):
            item.data = item.other.model_copy(update={"price": item.data.price, "sizes": item.data.sizes})
        elif seen != _norm(item.data.original_name) and "name_unclear" not in item.flags:
            item.flags.append("name_unclear")
    if "price_unclear" in disputed:
        if price is not None and price in (_prices(item.data), _prices(item.other)):
            item.data = _with_prices(item.data, answer)
        else:
            item.flags.append("price_unclear")


async def _recheck(reader: _Reader, image_url: str, items: list[_Item]) -> None:
    disputed = [(item, found) for item in items if (found := _disputes(item))]
    if not disputed:
        return
    wanted = [
        {"id": n, "category": item.category, "dish": item.data.original_name or item.data.name}
        for n, (item, _) in enumerate(disputed)
    ]
    logger.info("Menu page: reads differ on %d of %d dishes, reading those again", len(disputed), len(items))
    answers: dict[int, RecheckItem] = {}
    try:
        result = await reader.ask(
            _RECHECK_PROMPT, json.dumps(wanted, ensure_ascii=False), image_url, Recheck
        )
        answers = {a.id: a for a in result.items}
    except Exception:
        logger.exception("Third read failed; %d dishes stay flagged", len(disputed))
    for n, (item, found) in enumerate(disputed):
        _settle(item, found, answers.get(n))


async def _read_page(reader: _Reader, image_url: str, language: str) -> tuple[list[_Item], bool]:
    """(dishes of one page, page has unreadable parts). Raises when both reads fail."""
    system = _READ_PROMPT.replace("{language}", language)
    reads = await asyncio.gather(
        *(reader.ask(system, "Read this menu page.", image_url, ScanPage) for _ in range(2)),
        return_exceptions=True,
    )
    good = [r for r in reads if isinstance(r, ScanPage)]
    if not good:
        raise RuntimeError("Both reads of a menu page failed.") from reads[0]
    unclear = any(r.has_unreadable_parts for r in good)
    if len(good) == 1:
        items = _flat(good[0])
        for item in items:
            item.flags.append("single_read")
        return items, unclear
    items = _pair(_flat(good[0]), _flat(good[1]))
    await _recheck(reader, image_url, items)
    return items, unclear


def _flag_oddities(categories: list[dict[str, Any]]) -> None:
    """Checks that need no model: empty prices, prices far from their section, two prices for one dish."""
    by_name: dict[str, list[dict[str, Any]]] = {}
    for category in categories:
        prices = sorted(i["base_price"] for i in category["items"] if i["base_price"] > 0)
        median = prices[len(prices) // 2] if len(prices) >= 3 else None
        for item in category["items"]:
            price = item["base_price"]
            if price <= 0:
                if "price_unclear" not in item["flags"]:
                    item["flags"].append("price_missing")
            elif item.get("sizes") and any(s["price"] <= 0 for s in item["sizes"]):
                if "price_unclear" not in item["flags"]:
                    item["flags"].append("price_missing")
            elif median and not median / OUTLIER_FACTOR <= price <= median * OUTLIER_FACTOR:
                item["flags"].append("price_outlier")
            by_name.setdefault(_norm(item["name"]), []).append(item)
    for items in by_name.values():
        if len({_listed_prices(i) for i in items}) > 1:
            for item in items:
                item["flags"].append("duplicate")


def _listed_prices(item: dict[str, Any]) -> tuple[float, ...]:
    return tuple(s["price"] for s in item.get("sizes") or []) or (item["base_price"],)


def _build_menu(pages: list[tuple[int, list[_Item]]]) -> list[dict[str, Any]]:
    categories: dict[str, dict[str, Any]] = {}
    for number, items in pages:
        for found in items:
            name = found.category
            category = categories.setdefault(
                _norm(name), {"name": name, "translations": {}, "items": []}
            )
            sizes = [
                {"name": s.name.strip(), "price": _price(s.price) or 0, "translations": {}}
                for s in found.data.sizes[:MAX_ITEM_SIZES]
            ]
            sizes.sort(key=lambda s: s["price"] or float("inf"))
            if len(sizes) > 1:
                price = min((s["price"] for s in sizes if s["price"]), default=0)
            else:  # a single size is just the price
                price = (sizes[0]["price"] if sizes else 0) or _price(found.data.price) or 0
                sizes = []
            item = {
                "name": found.data.name.strip() or found.data.original_name.strip(),
                "description": (found.data.description or "").strip() or None,
                "base_price": price,
                "sizes": sizes,
                "translations": {},
                "page": number,
                "flags": list(found.flags),
            }
            # The same line photographed twice (overlapping photos) is one dish.
            if any(
                i["page"] != number
                and _norm(i["name"]) == _norm(item["name"])
                and _listed_prices(i) == _listed_prices(item)
                for i in category["items"]
            ):
                continue
            category["items"].append(item)
    return [c for c in categories.values() if c["items"]]


async def scan_menu(image_urls: list[str], source_locale: str) -> dict[str, Any]:
    """The draft menu read from `image_urls` (one per page), written in `source_locale`.

    A page that cannot be read at all is listed in `failed_pages` and the others are kept."""
    if not image_urls:
        raise ValueError("At least one image is required.")
    started = time.monotonic()
    reader = _Reader()
    language = _LOCALE_LABELS.get(source_locale, "English")
    async with asyncio.timeout(SCAN_TIMEOUT_SECONDS):
        results = await asyncio.gather(
            *(_read_page(reader, url, language) for url in image_urls), return_exceptions=True
        )
    pages: list[tuple[int, list[_Item]]] = []
    failed: list[int] = []
    unclear: list[int] = []
    for number, result in enumerate(results, start=1):
        if isinstance(result, BaseException):
            logger.error("Menu page %d could not be read", number, exc_info=result)
            failed.append(number)
            continue
        items, has_unreadable = result
        pages.append((number, items))
        if has_unreadable:
            unclear.append(number)
    if len(failed) == len(image_urls):
        raise RuntimeError("No menu page could be read.")
    categories = _build_menu(pages)
    if not categories:
        raise EmptyScanError("No dishes found in the menu photos.")
    _flag_oddities(categories)
    items = [item for category in categories for item in category["items"]]
    logger.info(
        "Menu scan done: pages=%d failed=%s unclear=%s dishes=%d flagged=%d flags=%s calls=%s seconds=%.0f",
        len(image_urls),
        failed,
        unclear,
        len(items),
        sum(1 for item in items if item["flags"]),
        dict(Counter(flag for item in items for flag in item["flags"])),
        dict(reader.answered),
        time.monotonic() - started,
    )
    return {"categories": categories, "failed_pages": failed, "unclear_pages": unclear}
