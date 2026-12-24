"""The kitchen ticket as a 1-bit picture, so Hebrew prints on any printer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont

from core.locales import LOCALES

_FONTS = Path(__file__).resolve().parents[2] / "assets" / "fonts"
_MARGIN = 8

_WORDS = {
    "en": {"table": "Table {n}", "general": "No table", "waiter": "Waiter", "notes": "Notes", "test": "Test page",
           "pickup": "Pickup", "count": "Items: {n}"},
    "he": {"table": "שולחן {n}", "general": "ללא שולחן", "waiter": "מלצר", "notes": "הערות", "test": "דף בדיקה",
           "pickup": "לאיסוף", "count": "סה״כ פריטים: {n}"},
}


@lru_cache(maxsize=8)
def _font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    # BASIC layout draws left to right as given; we reorder ourselves (raqm would reorder twice,
    # and whether it exists depends on the machine).
    return ImageFont.truetype(
        str(_FONTS / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size,
        layout_engine=ImageFont.Layout.BASIC,
    )


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if font.getlength(candidate) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        while font.getlength(word) > width and len(word) > 1:  # one very long word
            cut = next(i for i in range(len(word), 0, -1) if font.getlength(word[:i]) <= width or i == 1)
            lines.append(word[:cut])
            word = word[cut:]
        current = word
    return [*lines, current] if current else lines


_REMOVAL = ("ללא", "בלי", "no ", "without ")
_INDENT = 32
_TAIL = 130  # blank paper (about four lines), so the cutter does not reach the text


@dataclass(frozen=True)
class Row:
    text: str  # "-" with size 0 is a rule
    size: int = 0
    bold: bool = False
    align: str = "start"  # or "center"
    indent: bool = False
    boxed: bool = False  # white on black: allergies and notes must not be missed


RULE = Row("-")


def _modifier(name: str) -> str:
    """"- no onion" for a removal, "+ tahini" for an addition."""
    name = name.strip()
    return f"{'-' if name.lower().startswith(_REMOVAL) else '+'} {name}"


def ticket_rows(order: dict[str, Any] | None, *, locale: str, timezone: str) -> list[Row]:
    words = _WORDS.get(locale, _WORDS["en"])
    if order is None:
        return [Row("Tafrito", 40, True), Row(words["test"], 30), Row("אבגדה abcde 12345", 26)]
    if order.get("table_number"):
        where = words["table"].format(n=order["table_number"])
    elif order.get("source") == "named":
        where = words["pickup"]
    else:
        where = words["waiter"] if order.get("source") == "waiter" else words["general"]
    rows = [Row(where, 60, True, "center")]
    if order.get("guest_label"):
        rows.append(Row(str(order["guest_label"]), 36, True, "center"))
    number = f"#{order['display_number']}"
    try:
        created = datetime.fromisoformat(str(order["created_at"]).replace("Z", "+00:00"))
        number += f"   {created.astimezone(ZoneInfo(timezone)).strftime('%H:%M  %d/%m')}"
    except (KeyError, ValueError, OSError):
        pass
    rows += [Row(number, 34, True, "center"), RULE]
    lines = order.get("lines") or []
    for line in lines:
        variant = f" ({line['variant_name']})" if line.get("variant_name") else ""
        rows.append(Row(f"{line['quantity']} × {line['name_snapshot']}{variant}", 34, True))
        rows += [Row(_modifier(str(m.get("name", ""))), 28, indent=True)
                 for m in line.get("modifier_snapshot") or []]
        if line.get("notes"):
            rows.append(Row(str(line["notes"]), 30, True, boxed=True))
    if order.get("notes"):
        rows.append(Row(f"{words['notes']}: {order['notes']}", 30, True, boxed=True))
    count = sum(int(line["quantity"]) for line in lines)
    return [*rows, RULE, Row(words["count"].format(n=count), 28, True, "center")]


def render_ticket(order: dict[str, Any] | None, *, width: int, locale: str, timezone: str) -> Image.Image:
    rtl = LOCALES.get(locale, False)
    usable = width - 2 * _MARGIN
    # Each entry: the row, its wrapped lines, its font and the height it takes.
    drawn: list[tuple[Row, list[str], ImageFont.FreeTypeFont | None, int]] = []
    for row in ticket_rows(order, locale=locale, timezone=timezone):
        if not row.size:
            drawn.append((row, [], None, 20))
            continue
        font = _font(row.size, row.bold)
        room = usable - (_INDENT if row.indent else 0) - (20 if row.boxed else 0)
        parts = _wrap(row.text, font, room)
        drawn.append((row, parts, font, int(row.size * 1.35) * len(parts) + (16 if row.boxed else 0)))

    image = Image.new("1", (width, sum(h for *_, h in drawn) + 8 + _TAIL), 1)
    pen = ImageDraw.Draw(image)
    y = 8
    for row, parts, font, height in drawn:
        if font is None:
            pen.line([(_MARGIN, y + 9), (width - _MARGIN, y + 9)], fill=0, width=3)
            y += height
            continue
        ink, top = 0, y
        if row.boxed:
            pen.rectangle([(_MARGIN, y + 3), (width - _MARGIN, y + height - 5)], fill=0)
            ink, top = 1, y + 6
        inset = _MARGIN + (_INDENT if row.indent else 0) + (10 if row.boxed else 0)
        for part in parts:
            shown = get_display(part, base_dir="R" if rtl else "L")
            if row.align == "center":
                x, anchor = width // 2, "ma"
            else:
                x, anchor = (width - inset, "ra") if rtl else (inset, "la")
            pen.text((x, top), shown, font=font, fill=ink, anchor=anchor)
            top += int(row.size * 1.35)
        y += height
    return image
