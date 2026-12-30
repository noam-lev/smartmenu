"""Daily job: email the owner a week before a card trial turns into a charge.

Polar sends its own reminder three days before; this one comes earlier, with the amount and where to
cancel. It runs with the trial-end job's endpoint but does not depend on LIFECYCLE_ENABLED.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from core.config import Settings
from db.stores.billing import BillingStore
from services.billing import parse_product_ids
from services.polar_client import PolarClient, PolarError

logger = logging.getLogger(__name__)

REMIND_DAYS_BEFORE = 7
_SYMBOLS = {"usd": "$", "ils": "₪", "eur": "€", "gbp": "£"}

Notify = Callable[..., Awaitable[None]]


def format_amount(cents: int, currency: str) -> str:
    number = f"{cents // 100:,}" if cents % 100 == 0 else f"{cents / 100:,.2f}"
    symbol = _SYMBOLS.get(currency.lower())
    return f"{symbol}{number}" if symbol else f"{number} {currency.upper()}"


def discounted(cents: int, discount: Any, currency: str) -> int:
    """`cents` after a Polar discount (percentage in basis points, or a fixed amount per currency)."""
    if not isinstance(discount, dict):
        return cents
    if discount.get("basis_points"):
        return cents - cents * int(discount["basis_points"]) // 10_000
    off = (discount.get("amounts") or {}).get(currency)
    if off is None and discount.get("currency") == currency:
        off = discount.get("amount")
    return max(0, cents - int(off or 0))


async def _next_charge(client: PolarClient, subscription_id: str, settings: Settings) -> tuple[str, str] | None:
    """(plan, price) of the first charge, honouring a plan change waiting for the end of the trial."""
    live = await client.get_subscription(subscription_id)
    if live.get("status") != "trialing" or live.get("cancel_at_period_end"):
        return None
    pending = (live.get("pending_update") or {}).get("product_id")
    product_id = str(pending or live.get("product_id") or "")
    product = parse_product_ids(settings.polar_product_ids).get(product_id)
    currency = str(live.get("currency") or "usd").lower()
    cents: Any = live.get("amount")
    if pending:
        cents = (await client.get_product_prices(product_id)).get(currency)
        if isinstance(cents, int):  # `amount` already includes a coupon; a list price does not
            cents = discounted(cents, live.get("discount"), currency)
    if product is None or not isinstance(cents, int):
        return None
    return product[0], format_amount(cents, currency)


async def run_card_reminders(
    store: BillingStore, client: PolarClient, settings: Settings, notify: Notify, now: datetime
) -> dict[str, int]:
    counts = {"card_reminders": 0, "card_reminder_errors": 0}
    for row in await store.card_trials_to_remind(now, now + timedelta(days=REMIND_DAYS_BEFORE)):
        try:
            charge = await _next_charge(client, str(row["external_subscription_id"]), settings)
            if charge is None:
                continue
            # Marked first: a lost reminder is better than a duplicate, and Polar still sends its own.
            await store.mark_card_reminder(str(row["id"]), now)
            await notify(str(row["restaurant_id"]), str(row["card_trial_end"]), *charge)
            counts["card_reminders"] += 1
        except (PolarError, KeyError, ValueError):
            logger.exception("Card-trial reminder failed for subscription row %s", row.get("id"))
            counts["card_reminder_errors"] += 1
    return counts
