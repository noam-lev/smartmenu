"""Call a waiter / ask for the bill from a table."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from api.dependencies import (
    RestaurantAccessContext,
    get_accounts,
    get_supabase_client,
    verify_staff_access,
)
from api.routes.orders import _client_ip, _refuse, get_orders
from api.routes.staff import _capabilities
from db.stores.accounts import AccountStore
from db.stores.orders import OrderStore
from db.stores.service_calls import ServiceCallStore
from services.order_service import hash_ip

logger = logging.getLogger(__name__)

diner_router = APIRouter(tags=["diner"])
owner_router = APIRouter(tags=["owner"])

MAX_PER_IP = 10  # per ten minutes; a whole table may share one address
MAX_OPEN_PER_RESTAURANT = 40
COOLDOWN_MINUTES = 1


def get_calls(client: Client = Depends(get_supabase_client)) -> ServiceCallStore:
    return ServiceCallStore(client)


class CallBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table_number: int = Field(ge=1, le=9999)
    kind: Literal["waiter", "bill"]


@diner_router.post("/service-calls/{restaurant_slug}", status_code=status.HTTP_201_CREATED)
async def call_from_table(
    restaurant_slug: str,
    body: CallBody,
    request: Request,
    client: Client = Depends(get_supabase_client),
    store: OrderStore = Depends(get_orders),
    calls: ServiceCallStore = Depends(get_calls),
    accounts: AccountStore = Depends(get_accounts),
) -> dict[str, str]:
    restaurant, caps = await _capabilities(restaurant_slug, store, accounts, client)
    if not caps.waiter_call:
        raise _refuse("calls_off", "Calling a waiter is not available here.", status.HTTP_403_FORBIDDEN)
    if caps.table_count and body.table_number > caps.table_count:
        raise _refuse("bad_table", "Please scan the code on your table again.")

    restaurant_id = str(restaurant["id"])
    ip_hash = hash_ip(restaurant_id, _client_ip(request))
    open_calls = await calls.open_calls(restaurant_id)
    if any(c["table_number"] == body.table_number and c["kind"] == body.kind for c in open_calls):
        return {"status": "already"}  # already on its way
    recent = await calls.recent(restaurant_id, 10)
    if (
        len(open_calls) >= MAX_OPEN_PER_RESTAURANT
        or sum(1 for c in recent if c.get("client_ip_hash") == ip_hash) >= MAX_PER_IP
    ):
        raise _refuse("too_many_calls", "Please ask the staff directly.", status.HTTP_429_TOO_MANY_REQUESTS)
    just_now = await calls.recent(restaurant_id, COOLDOWN_MINUTES)
    if any(c["table_number"] == body.table_number and c["kind"] == body.kind for c in just_now):
        raise _refuse("cooldown", "Please wait a minute.", status.HTTP_429_TOO_MANY_REQUESTS)
    try:
        await calls.add(restaurant_id, body.table_number, body.kind, ip_hash)
    except Exception as exc:  # noqa: BLE001 - two phones at once hit the unique index
        if "uq_service_calls_open" not in str(exc):
            raise
        return {"status": "already"}
    return {"status": "open"}


@owner_router.patch("/{restaurant_slug}/service-calls/{call_id}", status_code=status.HTTP_204_NO_CONTENT)
async def mark_handled(
    call_id: uuid.UUID,
    access: RestaurantAccessContext = Depends(verify_staff_access),
    calls: ServiceCallStore = Depends(get_calls),
) -> None:
    if not await calls.handle(access["restaurant_id"], str(call_id)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")
