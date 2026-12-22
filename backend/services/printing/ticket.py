"""The kitchen ticket as a 1-bit picture, so Hebrew prints on any printer."""

from __future__ import annotations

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
    "en": {"table": "Table {n}", "general": "No table", "waiter": "Waiter", "notes": "Notes", "test": "Test page"},
    "he": {"table": "שולחן {n}", "general": "ללא שולחן", "waiter": "מלצר", "notes": "הערות", "test": "דף בדיקה"},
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


def ticket_rows(order: dict[str, Any] | None, *, locale: str, timezone: str) -> list[tuple[str, int, bool]]:
    """(text, font size, bold) per row; ("-", 0, False) is a rule."""
    words = _WORDS.get(locale, _WORDS["en"])
    if order is None:
        return [("Tafrito", 40, True), (words["test"], 30, False), ("אבגדה abcde 12345", 26, False)]
    where = (
        words["table"].format(n=order["table_number"]) if order.get("table_number")
        else words["waiter"] if order.get("source") == "waiter" else words["general"]
    )
    name = str(order.get("guest_label") or "")
    if name:
        where = f"{where} · {name}" if order.get("table_number") else name
    rows: list[tuple[str, int, bool]] = [(f"#{order['display_number']}", 56, True), (where, 36, True)]
    try:
        created = datetime.fromisoformat(str(order["created_at"]).replace("Z", "+00:00"))
        rows.append((created.astimezone(ZoneInfo(timezone)).strftime("%d/%m %H:%M"), 24, False))
    except (KeyError, ValueError, OSError):
        pass
    rows.append(("-", 0, False))
    for line in order.get("lines") or []:
        variant = f" ({line['variant_name']})" if line.get("variant_name") else ""
        rows.append((f"{line['quantity']} × {line['name_snapshot']}{variant}", 32, True))
        rows += [(f"+ {m.get('name', '')}", 26, False) for m in line.get("modifier_snapshot") or []]
        if line.get("notes"):
            rows.append((f"* {line['notes']}", 26, False))
    if order.get("notes"):
        rows += [("-", 0, False), (f"{words['notes']}: {order['notes']}", 28, True)]
    return rows


def render_ticket(order: dict[str, Any] | None, *, width: int, locale: str, timezone: str) -> Image.Image:
    rtl = LOCALES.get(locale, False)
    usable = width - 2 * _MARGIN
    drawn: list[tuple[str, ImageFont.FreeTypeFont | None, int]] = []
    for text, size, bold in ticket_rows(order, locale=locale, timezone=timezone):
        if not size:
            drawn.append(("-", None, 16))
            continue
        font = _font(size, bold)
        drawn += [(part, font, int(size * 1.35)) for part in _wrap(text, font, usable)]

    image = Image.new("1", (width, sum(h for *_, h in drawn) + 24), 1)
    pen = ImageDraw.Draw(image)
    y = 8
    for text, font, height in drawn:
        if font is None:
            pen.line([(_MARGIN, y + 7), (width - _MARGIN, y + 7)], fill=0, width=2)
        else:
            shown = get_display(text, base_dir="R" if rtl else "L")
            x, anchor = (width - _MARGIN, "ra") if rtl else (_MARGIN, "la")
            pen.text((x, y), shown, font=font, fill=0, anchor=anchor)
        y += height
    return image
