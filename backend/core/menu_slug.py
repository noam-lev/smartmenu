"""Menu URL slugs (``/restaurants/<restaurant>/menus/<slug>``)."""

from __future__ import annotations

import re
import unicodedata

DEFAULT_MENU_SLUG = "main-menu"
# Reserved URL segment: "show whatever the schedule says right now". QR codes use it, so
# they keep working when the menu changes during the day. No menu may take this slug.
FOLLOW_SCHEDULE_SLUG = "current"
MAX_MENU_SLUG_LEN = 60


def slugify_menu_name(name: str | None) -> str:
    """ASCII slug from a menu name, or "" when nothing Latin is left (e.g. Hebrew only)."""
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:MAX_MENU_SLUG_LEN].strip("-")


def unique_slug(base: str, taken: set[str]) -> str:
    taken = set(taken) | {FOLLOW_SCHEDULE_SLUG}
    if base not in taken:
        return base
    n = 2
    while True:
        suffix = f"-{n}"
        candidate = f"{base[: MAX_MENU_SLUG_LEN - len(suffix)].rstrip('-')}{suffix}"
        if candidate not in taken:
            return candidate
        n += 1
