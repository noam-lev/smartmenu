"""The menu page's beacon: what diners look at, without cookies or stored IPs."""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from api.dependencies import get_supabase_client
from core.config import get_settings
from db.stores.menu_events import MenuEventStore

logger = logging.getLogger(__name__)

router = APIRouter(tags=["diner"])

_BOTS = re.compile(r"bot|crawl|spider|slurp|headless|lighthouse|pingdom", re.IGNORECASE)
# Per address and process. Generous: a whole restaurant may share one Wi-Fi address.
_WINDOW_SECONDS = 60
_MAX_PER_WINDOW = 120
_recent: dict[str, tuple[float, int]] = {}


class MenuEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["menu_viewed", "item_opened", "category_viewed", "language_changed", "cart_item_added"]
    item_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    locale: str = Field(default="", max_length=8)


class MenuEventBatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    menu_id: uuid.UUID
    source: Literal["qr", "table", "link"] = "link"
    lcp_ms: int | None = Field(default=None, ge=0, le=120_000)
    table: int | None = Field(default=None, ge=1, le=9999)
    events: list[MenuEvent] = Field(min_length=1, max_length=30)


def get_menu_events(client: Client = Depends(get_supabase_client)) -> MenuEventStore:
    return MenuEventStore(client)


def _too_many(ip: str) -> bool:
    now = time.monotonic()
    if len(_recent) > 10_000:
        _recent.clear()
    start, count = _recent.get(ip, (now, 0))
    if now - start >= _WINDOW_SECONDS:
        start, count = now, 0
    _recent[ip] = (start, count + 1)
    return count >= _MAX_PER_WINDOW


def _visitor(restaurant_id: str, ip: str, agent: str) -> str:
    """Tells visitors apart within one day only; the secret keeps it from being reversed."""
    day = datetime.now(timezone.utc).date().isoformat()
    message = f"{day}|{restaurant_id}|{ip}|{agent}".encode()
    return hmac.new(get_settings().supabase_service_key.encode(), message, hashlib.sha256).hexdigest()[:16]


@router.post("/events/{restaurant_slug}", status_code=status.HTTP_204_NO_CONTENT)
async def record_menu_events(
    restaurant_slug: str,
    body: MenuEventBatch,
    request: Request,
    store: MenuEventStore = Depends(get_menu_events),
) -> Response:
    done = Response(status_code=status.HTTP_204_NO_CONTENT)
    ip = request.client.host if request.client and request.client.host else "unknown"
    agent = request.headers.get("user-agent", "")[:300]
    if not agent or _BOTS.search(agent) or _too_many(ip):
        return done
    try:  # counting must never show up as an error on a menu page
        restaurant_id = await store.restaurant_id(restaurant_slug)
        if restaurant_id is None:
            return done
        wanted = sorted({str(e.item_id) for e in body.events if e.item_id})
        items = await store.own_items(restaurant_id, wanted) if wanted else set()
        visitor = _visitor(restaurant_id, ip, agent)
        rows: list[dict[str, Any]] = [
            {
                "restaurant_id": restaurant_id,
                "menu_id": str(body.menu_id),
                "event_type": e.type,
                "item_id": str(e.item_id) if e.item_id and str(e.item_id) in items else None,
                "category_id": str(e.category_id) if e.category_id else None,
                "locale": e.locale or None,
                "source": body.source,
                "table_number": body.table,
                "visitor": visitor,
                "lcp_ms": body.lcp_ms if e.type == "menu_viewed" else None,
            }
            for e in body.events
        ]
        await store.insert(rows)
    except Exception:
        logger.warning("Menu events were not saved for %s", restaurant_slug, exc_info=True)
    return done
