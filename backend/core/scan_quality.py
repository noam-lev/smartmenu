"""How far the published menu is from what the scan read (the OCR quality signal).

Only the source language is compared; translations and photos are not scan output.
Both arguments use the draft menu format of `core.draft_menu`.
"""

from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher
from typing import Any

# Below this similarity a missing dish and a new one are two different dishes, not a rename.
RENAME_RATIO = 0.6


def _dishes(menu: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for category in menu.get("categories") or [] for item in category.get("items") or []]


def _text(value: Any) -> str:
    return " ".join(str(value or "").split())


def _price(item: dict[str, Any]) -> tuple[float, ...]:
    """The dish's price, followed by the price of every size."""
    prices = [item.get("base_price"), *(size.get("price") for size in item.get("sizes") or [])]
    return tuple(round(float(p or 0), 2) for p in prices)


def scan_summary(menu: dict[str, Any], seconds: float) -> dict[str, Any]:
    """Numbers about one scan result. No menu text."""
    dishes = _dishes(menu)
    return {
        "seconds": round(seconds, 1),
        "failed_pages": len(menu.get("failed_pages") or []),
        "unclear_pages": len(menu.get("unclear_pages") or []),
        "dishes": len(dishes),
        "sized": sum(1 for d in dishes if d.get("sizes")),
        "flagged": sum(1 for d in dishes if d.get("flags")),
        "flags": dict(Counter(flag for d in dishes for flag in d.get("flags") or [])),
    }


def edit_counts(original: dict[str, Any], final: dict[str, Any]) -> dict[str, int]:
    """Dishes added, removed, renamed, repriced and re-described between scan and publish."""
    scanned, published = _dishes(original), _dishes(final)
    free = list(published)
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    unmatched: list[dict[str, Any]] = []
    for dish in scanned:  # exact names first; among same-named dishes prefer the same price
        same = [p for p in free if _text(p.get("name")) == _text(dish.get("name"))]
        if same:
            match = next((p for p in same if _price(p) == _price(dish)), same[0])
            free.remove(match)
            pairs.append((dish, match))
        else:
            unmatched.append(dish)
    removed = 0
    for dish in unmatched:
        name = _text(dish.get("name"))
        scored = [(SequenceMatcher(None, name, _text(p.get("name"))).ratio(), i) for i, p in enumerate(free)]
        ratio, index = max(scored, default=(0.0, -1))
        if ratio >= RENAME_RATIO:
            pairs.append((dish, free.pop(index)))
        else:
            removed += 1
    return {
        "scanned": len(scanned),
        "published": len(published),
        "added": len(free),
        "removed": removed,
        "renamed": sum(1 for a, b in pairs if _text(a.get("name")) != _text(b.get("name"))),
        "repriced": sum(1 for a, b in pairs if _price(a) != _price(b)),
        "redescribed": sum(1 for a, b in pairs if _text(a.get("description")) != _text(b.get("description"))),
    }
