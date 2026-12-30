"""The waiter's view of the dining room: tables, serving, the bill and closing a table."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, status
from supabase import Client

from api.dependencies import (
    RestaurantAccessContext,
    get_supabase_client,
    verify_staff_access,
)
from api.routes.orders import _move, _refuse, get_service_calls
from core.business_day import day_start
from core.order_pricing import money
from db.stores.floor import FloorStore
from db.stores.service_calls import ServiceCallStore

logger = logging.getLogger(__name__)

router = APIRouter(tags=["owner"])


def get_floor_store(client: Client = Depends(get_supabase_client)) -> FloorStore:
    return FloorStore(client)


@router.get("/{restaurant_slug}/floor")
async def floor(
    access: RestaurantAccessContext = Depends(verify_staff_access),
    store: FloorStore = Depends(get_floor_store),
    calls: ServiceCallStore = Depends(get_service_calls),
) -> dict[str, Any]:
    restaurant_id = access["restaurant_id"]
    today = day_start(await store.settings(restaurant_id))
    waiting = await store.list_active(restaurant_id, today)
    return {
        # orders with no table still need someone to accept them, so the map says so
        "unseated": [o["id"] for o in waiting if o["status"] == "new" and o["table_number"] is None],
        "sessions": await store.open_sessions(restaurant_id),
        "calls": await calls.open_calls(restaurant_id),
    }


@router.post("/{restaurant_slug}/orders/{order_id}/served")
async def mark_served(
    order_id: uuid.UUID,
    access: RestaurantAccessContext = Depends(verify_staff_access),
    store: FloorStore = Depends(get_floor_store),
) -> dict[str, str]:
    restaurant_id = access["restaurant_id"]
    row = await store.order_state(restaurant_id, str(order_id))
    if row is None:
        raise _refuse("not_found", "Order not found.", status.HTTP_404_NOT_FOUND)
    if row["status"] not in ("in_progress", "completed"):
        raise _refuse("bad_transition", "The order was already changed.", status.HTTP_409_CONFLICT)
    if row["status"] == "in_progress":  # the kitchen never pressed "ready"
        await _move(store, access, str(order_id), "completed")
    await store.mark_served(restaurant_id, [str(order_id)])
    return {"status": "served"}


@router.post("/{restaurant_slug}/tables/{table_number}/close")
async def close_table(
    table_number: int,
    force: bool = False,
    access: RestaurantAccessContext = Depends(verify_staff_access),
    store: FloorStore = Depends(get_floor_store),
) -> dict[str, Any]:
    restaurant_id = access["restaurant_id"]
    session = next(
        (s for s in await store.open_sessions(restaurant_id) if s["table_number"] == table_number), None
    )
    if session is None:
        raise _refuse("not_open", "This table is not open.", status.HTTP_404_NOT_FOUND)
    live = [o for o in session["orders"] if o["status"] != "cancelled"]
    if any(o["status"] == "new" for o in live):
        raise _refuse("pending_orders", "Accept or cancel the waiting order first.", status.HTTP_409_CONFLICT)
    unserved = [str(o["id"]) for o in live if not o.get("served_at")]
    if unserved and not force:
        raise _refuse("unserved", "Some dishes were not served yet.", status.HTTP_409_CONFLICT)
    if unserved:
        await store.mark_served(restaurant_id, unserved)
    currency = str(live[0]["currency"]) if live else "ILS"
    total = float(money(sum(money(o["total"], currency) for o in live), currency))
    await store.close_session(restaurant_id, str(session["id"]), table_number, total, access["user_id"])
    return {"total": total}
