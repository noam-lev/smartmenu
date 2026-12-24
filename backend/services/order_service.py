"""Placing an order: channel rules, spam protection, pricing, then one atomic write."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from typing import Any, Final

from postgrest.exceptions import APIError

from core.currencies import DEFAULT_CURRENCY
from core.ordering import DEFAULT_REJECT_FROM
from core.order_pricing import (
    OrderError,
    RequestedLine,
    apply_tax,
    money,
    parse_tax_settings,
    price_lines,
)
from db.stores.menu_read import MenuReadStore
from db.stores.orders import OrderStore

logger = logging.getLogger(__name__)

# Spam limits. A whole restaurant often shares one Wi-Fi address, so the per-address limit is
# generous and the per-device one tight.
MAX_PER_IP: Final[int] = 30
MAX_PER_DEVICE: Final[int] = 6
WINDOW_MINUTES: Final[int] = 10
MAX_WAITING_PER_RESTAURANT: Final[int] = 30
MAX_PER_RESTAURANT_PER_DAY: Final[int] = 800


class TooManyOrders(OrderError):
    pass


def hash_ip(restaurant_id: str, ip: str) -> str:
    return hashlib.sha256(f"{restaurant_id}:{ip}".encode()).hexdigest()[:32]


async def check_limits(
    store: OrderStore, restaurant_id: str, *, ip_hash: str, device_id: str, table_number: int | None,
    table_reject_from: int = DEFAULT_REJECT_FROM,
    since: datetime | None = None,
) -> None:
    """Raise when a diner order would look like spam. Staff orders are not limited."""
    if await store.is_blocked(restaurant_id, ip_hash, device_id):
        raise TooManyOrders("blocked", "Ordering is not available from this device. Please ask the staff.")
    if (
        await store.count(restaurant_id, minutes=WINDOW_MINUTES, device_id=device_id) >= MAX_PER_DEVICE
        or await store.count(restaurant_id, minutes=WINDOW_MINUTES, client_ip_hash=ip_hash) >= MAX_PER_IP
    ):
        raise TooManyOrders("too_many_orders", "Too many orders in a short time. Please wait a few minutes.")
    if table_number is not None:
        waiting = await store.count(restaurant_id, statuses=["new"], table_number=table_number, since=since)
        if waiting >= table_reject_from - 1:
            raise TooManyOrders("table_busy", "This table already has orders waiting. Please ask the staff.")
    if (
        await store.count(restaurant_id, statuses=["new"], since=since) >= MAX_WAITING_PER_RESTAURANT
        or await store.count(restaurant_id, minutes=24 * 60) >= MAX_PER_RESTAURANT_PER_DAY
    ):
        raise TooManyOrders("restaurant_busy", "The restaurant is busy right now. Please try again shortly.")


async def place_order(
    *,
    store: OrderStore,
    menus: MenuReadStore,
    restaurant: dict[str, Any],
    lines: list[RequestedLine],
    order: dict[str, Any],
    menu_id: str | None = None,
    check_schedule: bool = True,
) -> dict[str, Any]:
    """Price `lines` from the database and write the order. `order` carries channel fields."""
    restaurant_id = str(restaurant["id"])
    settings = restaurant.get("settings") or {}
    currency = str(settings.get("currency") or DEFAULT_CURRENCY)
    locale = str(settings.get("default_locale") or "en")

    if check_schedule:
        open_menus = await menus.orderable_menu_ids(str(restaurant["slug"]))
        if menu_id is not None:
            open_menus &= {menu_id}
    else:
        open_menus = await menus.menu_ids(restaurant_id)
    if not open_menus:
        raise OrderError("menu_closed", "This menu is not being served right now.")

    catalog = await store.catalog(restaurant_id, sorted({line.item_id for line in lines}), open_menus)
    priced = price_lines(lines, catalog, currency=currency, locale=locale)

    subtotal = money(sum(money(row["line_total"], currency) for row in priced), currency)
    tax = parse_tax_settings(settings)
    tax_amount, total = apply_tax(subtotal, tax, currency)
    try:
        return await store.create(
            restaurant_id,
            {
                **order,
                "subtotal": float(subtotal),
                "tax_mode": tax.mode,
                "tax_rate": float(tax.rate),
                "tax_label": tax.label,
                "tax_amount": float(tax_amount),
                "total": float(total),
                "currency": currency,
            },
            priced,
        )
    except APIError as exc:
        if "item_unavailable" in str(exc.message):
            raise OrderError("item_unavailable", "A dish in your order is no longer available.") from exc
        logger.exception("create_order failed for restaurant %s", restaurant_id)
        raise
