"""Orders: diners place and follow them; the restaurant sees and moves them."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from postgrest.exceptions import APIError
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from api.dependencies import (
    RestaurantAccessContext,
    get_accounts,
    get_supabase_client,
    verify_restaurant_access,
    verify_staff_access,
)
from core.business_day import day_start
from core.order_pricing import OrderError, RequestedLine
from core.ordering import ordering_capabilities, parse_ordering_settings
from db.stores.accounts import AccountStore
from db.stores.menu_read import MenuReadStore
from db.stores.modifiers import ModifierStore
from db.stores.orders import OrderStore
from db.stores.platform_flags import PlatformFlagsStore
from db.stores.service_calls import ServiceCallStore
from services import human_pass
from services.order_service import (
    MAX_WAITING_PER_RESTAURANT,
    TooManyOrders,
    check_limits,
    order_lock,
    unusual_table_traffic,
    hash_ip,
    place_order,
)
from services.turnstile import turnstile_enabled, verify_turnstile

logger = logging.getLogger(__name__)

diner_router = APIRouter(tags=["diner"])
owner_router = APIRouter(tags=["owner"])


def get_orders(client: Client = Depends(get_supabase_client)) -> OrderStore:
    return OrderStore(client)


def get_service_calls(client: Client = Depends(get_supabase_client)) -> ServiceCallStore:
    return ServiceCallStore(client)


def get_menu_reader(client: Client = Depends(get_supabase_client)) -> MenuReadStore:
    return MenuReadStore(client, ModifierStore(client))


class OrderLineBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    item_id: str = Field(min_length=1, max_length=64)
    quantity: int = Field(ge=1, le=20)
    variant_id: str | None = Field(default=None, max_length=64)
    option_ids: list[str] = Field(default_factory=list, max_length=30)
    notes: str = Field(default="", max_length=200)
    upsell: bool = False

    def requested(self) -> RequestedLine:
        return RequestedLine(
            item_id=self.item_id,
            quantity=self.quantity,
            variant_id=self.variant_id or None,
            option_ids=tuple(self.option_ids),
            notes=self.notes,
            upsell=self.upsell,
        )


class DinerOrderBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    channel: Literal["table", "named"]
    lines: list[OrderLineBody] = Field(min_length=1, max_length=30)
    idempotency_key: uuid.UUID
    device_id: uuid.UUID
    menu_id: str | None = Field(default=None, max_length=64)
    table_number: int | None = Field(default=None, ge=1, le=9999)
    name: str = Field(default="", max_length=40)
    phone: str = Field(default="", max_length=30)
    notes: str = Field(default="", max_length=300)
    turnstile_token: str | None = Field(default=None, max_length=4096)
    human_pass: str | None = Field(default=None, max_length=200)


class PlacedOrder(BaseModel):
    order_token: str
    display_number: int
    status: str
    total: float
    human_pass: str | None = None  # skips the CAPTCHA for a day


class OrderStatus(BaseModel):
    display_number: int
    status: str
    total: float
    currency: str
    created_at: str | None = None


def _refuse(code: str, message: str, http_status: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(status_code=http_status, detail={"code": code, "message": message})


def _placed(row: dict[str, Any]) -> PlacedOrder:
    return PlacedOrder(
        order_token=str(row["public_token"]),
        display_number=int(row["display_number"]),
        status=str(row["status"]),
        total=float(row["total"]),
    )


def _client_ip(request: Request) -> str:
    return request.client.host if request.client and request.client.host else "unknown"


@diner_router.post("/orders/{restaurant_slug}", response_model=PlacedOrder, status_code=status.HTTP_201_CREATED)
async def create_diner_order(
    restaurant_slug: str,
    body: DinerOrderBody,
    request: Request,
    client: Client = Depends(get_supabase_client),
    store: OrderStore = Depends(get_orders),
    menus: MenuReadStore = Depends(get_menu_reader),
    accounts: AccountStore = Depends(get_accounts),
) -> PlacedOrder:
    restaurant = await store.restaurant(restaurant_slug)
    if restaurant is None:
        raise _refuse("not_found", "Restaurant not found.", status.HTTP_404_NOT_FOUND)
    restaurant_id = str(restaurant["id"])

    sub_status, plan_tier = await accounts.subscription_status(restaurant_id)
    flags = await PlatformFlagsStore(client).flags()
    caps = ordering_capabilities(
        plan_tier or "free", sub_status, restaurant.get("settings"),
        free_gets_pro=flags["free_gets_pro_ordering"],
    )
    if body.channel not in caps.diner_channels:
        raise _refuse("ordering_off", "This restaurant is not taking orders here.", status.HTTP_403_FORBIDDEN)

    table_number = body.table_number if body.channel == "table" else None
    if body.channel == "table":
        if table_number is None or (caps.table_count and table_number > caps.table_count):
            raise _refuse("bad_table", "Please scan the code on your table again.")
    if body.channel == "named" and not body.name:
        raise _refuse("name_required", "Please tell us your name.")

    key = str(body.idempotency_key)
    # A retry of an order we already took: answer with it, before any limit or CAPTCHA.
    existing = await store.by_idempotency_key(restaurant_id, key)
    if existing:
        return _placed(existing)

    ip = _client_ip(request)
    ip_hash = hash_ip(restaurant_id, ip)
    device_id = str(body.device_id)
    since = day_start(restaurant.get("settings"))
    new_pass = None
    try:
        # Without a table there is nothing physical behind the order, so prove a person sent it.
        # A table order is asked for the same only when unusually many are arriving.
        if not human_pass.is_valid(body.human_pass, restaurant_id, device_id):
            needed = table_number is None or (
                turnstile_enabled() and await unusual_table_traffic(store, restaurant_id, table_number)
            )
            if needed:
                if not await verify_turnstile(body.turnstile_token, ip, action="order"):
                    if table_number is not None and not body.turnstile_token:
                        raise OrderError("captcha_required", "Please confirm you are a person and send again.")
                    raise OrderError("verification_failed", "Verification failed, please try again.")
                if turnstile_enabled():
                    new_pass = human_pass.issue(restaurant_id, device_id)
        async with order_lock(restaurant_id):
            await check_limits(
                store, restaurant_id, ip_hash=ip_hash, device_id=device_id, table_number=table_number,
                table_reject_from=parse_ordering_settings(restaurant.get("settings") or {}).table_reject_from,
                since=since,
            )
            prefs = (restaurant.get("settings") or {}).get("ordering") or {}
            result = await place_order(
                store=store,
                menus=menus,
                restaurant=restaurant,
                lines=[line.requested() for line in body.lines],
                menu_id=body.menu_id,
                order={
                    "source": body.channel,
                    "table_number": table_number,
                    "guest_label": body.name,
                    "customer_phone": body.phone,
                    "notes": body.notes,
                    "status": "in_progress" if prefs.get("auto_accept") is True else "new",
                    "idempotency_key": key,
                    "client_ip_hash": ip_hash,
                    "device_id": device_id,
                },
            )
    except TooManyOrders as exc:
        raise _refuse(exc.code, exc.message, status.HTTP_429_TOO_MANY_REQUESTS) from exc
    except OrderError as exc:
        raise _refuse(exc.code, exc.message) from exc
    placed = _placed(result)
    placed.human_pass = new_pass
    return placed


@diner_router.get("/order-status/{order_token}", response_model=OrderStatus)
async def diner_order_status(order_token: uuid.UUID, store: OrderStore = Depends(get_orders)) -> OrderStatus:
    row = await store.by_public_token(str(order_token))
    if row is None:
        raise _refuse("not_found", "Order not found.", status.HTTP_404_NOT_FOUND)
    return OrderStatus(
        display_number=int(row["display_number"]),
        status=str(row["status"]),
        total=float(row["total"]),
        currency=str(row["currency"]),
        created_at=row.get("created_at"),
    )


# -- restaurant side --------------------------------------------------------------------


class OrderStatusBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["in_progress", "completed", "cancelled"]


@owner_router.get("/{restaurant_slug}/orders")
async def list_orders(
    scope: Literal["active", "history"] = "active",
    access: RestaurantAccessContext = Depends(verify_staff_access),
    store: OrderStore = Depends(get_orders),
    service_calls: ServiceCallStore = Depends(get_service_calls),
) -> dict[str, Any]:
    restaurant_id = access["restaurant_id"]
    today = day_start(await store.settings(restaurant_id))
    if scope == "history":
        orders = await store.history(restaurant_id, today)
        busy = False
    else:
        orders = await store.list_active(restaurant_id, today)
        busy = sum(1 for o in orders if o["status"] == "new") >= MAX_WAITING_PER_RESTAURANT
    try:
        calls = await service_calls.open_calls(restaurant_id) if scope == "active" else []
    except APIError:  # the service_calls migration has not run yet: orders still work
        logger.warning("could not read service calls", exc_info=True)
        calls = []
    return {
        "calls": calls,
        "orders": orders,
        "busy": busy,  # diners are being turned away until orders are accepted
        "server_time": datetime.now(timezone.utc).isoformat(),
    }


async def _move(store: OrderStore, access: RestaurantAccessContext, order_id: str, to: str) -> None:
    try:
        await store.set_status(access["restaurant_id"], order_id, to, access["user_id"])
    except APIError as exc:
        if "order_not_found" in str(exc.message):
            raise _refuse("not_found", "Order not found.", status.HTTP_404_NOT_FOUND) from exc
        if "bad_transition" in str(exc.message):
            raise _refuse(
                "bad_transition", "The order was already changed.", status.HTTP_409_CONFLICT
            ) from exc
        raise


@owner_router.patch("/{restaurant_slug}/orders/{order_id}")
async def update_order_status(
    order_id: uuid.UUID,
    body: OrderStatusBody,
    access: RestaurantAccessContext = Depends(verify_staff_access),
    store: OrderStore = Depends(get_orders),
) -> dict[str, str]:
    # A waiter may withdraw an order only before it was accepted; after that it is the owner's call.
    if body.status == "cancelled" and access["role"] == "staff":
        row = await store.get(access["restaurant_id"], str(order_id))
        if row and row["status"] != "new":
            raise _refuse("owner_only", "Only the owner can cancel an accepted order.", status.HTTP_403_FORBIDDEN)
    await _move(store, access, str(order_id), body.status)
    return {"status": body.status}


@owner_router.post("/{restaurant_slug}/orders/{order_id}/block")
async def block_order_sender(
    order_id: uuid.UUID,
    delete_orders: bool = False,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    store: OrderStore = Depends(get_orders),
) -> dict[str, str]:
    """Cancel a prank order and stop its sender from ordering here again.

    With `delete_orders`, every order that phone ever sent here is erased instead.
    """
    row = await store.get(access["restaurant_id"], str(order_id))
    if row is None:
        raise _refuse("not_found", "Order not found.", status.HTTP_404_NOT_FOUND)
    if not delete_orders:
        await _move(store, access, str(order_id), "cancelled")
    # A table order comes from inside the restaurant, where everyone shares one address.
    await store.block(
        access["restaurant_id"],
        None if row.get("source") == "table" else row.get("client_ip_hash"),
        row.get("device_id"),
    )
    if not delete_orders:
        return {"status": "cancelled"}
    # By phone only: several diners may share the restaurant's address.
    await store.delete_orders(access["restaurant_id"], str(order_id), row.get("device_id"))
    return {"status": "deleted"}


@owner_router.get("/{restaurant_slug}/order-blocks")
async def list_blocks(
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    store: OrderStore = Depends(get_orders),
) -> dict[str, Any]:
    return {"blocks": await store.blocks(access["restaurant_id"])}


@owner_router.delete("/{restaurant_slug}/order-blocks/{block_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unblock_one(
    block_id: uuid.UUID,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    store: OrderStore = Depends(get_orders),
) -> None:
    await store.unblock(access["restaurant_id"], str(block_id))


@owner_router.delete("/{restaurant_slug}/order-blocks", status_code=status.HTTP_204_NO_CONTENT)
async def unblock_all(
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    store: OrderStore = Depends(get_orders),
) -> None:
    await store.unblock_all(access["restaurant_id"])
