"""One `menu_edited` event for each kind of edit an owner makes in a sitting.

Added as a router dependency, so no route has to remember to report itself. Only the kind of
edit and whether it carried an image are sent, never what was written.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator

from fastapi import Depends, Request

from api.dependencies import get_current_user
from services import analytics

_SITTING_SECONDS = 3600
# Path segment after the restaurant -> kind of edit. The last one in the path wins.
_KINDS = {
    "menu": "menu", "menus": "menu", "categories": "category", "items": "item", "upsells": "upsell",
    "modifier-groups": "modifier", "restaurant": "restaurant", "translate-missing": "translation",
}
_reported: dict[tuple[str, str], float] = {}


def _kind(path: str) -> str | None:
    # /api/owner/<slug>/...
    found = [_KINDS[part] for part in path.split("/")[4:] if part in _KINDS]
    return found[-1] if found else None


async def report_menu_edit(request: Request, user_id: str = Depends(get_current_user)) -> AsyncIterator[None]:
    yield  # a refused or failed request raises here, and nothing is reported
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return
    kind = _kind(request.url.path)
    if kind is None:
        return
    has_image = False
    try:
        body = await request.json()
        has_image = bool(isinstance(body, dict) and (body.get("image_url") or body.get("banner_image_url")))
    except Exception:  # no body, or not JSON
        pass
    now = time.monotonic()
    key = (user_id, f"{kind}:{has_image}")
    if now - _reported.get(key, -_SITTING_SECONDS) < _SITTING_SECONDS:
        return
    if len(_reported) > 10_000:
        _reported.clear()
    _reported[key] = now
    analytics.capture(user_id, "menu_edited", {"kind": kind, "has_image": has_image})
