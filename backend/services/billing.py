"""Polar billing: webhook signature check and the pure mapping from a Polar subscription to our row.

Nothing here talks to the network or the database, so every rule is unit-testable.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from core.features import CARD_TRIAL_DAYS, tier_level

logger = logging.getLogger(__name__)

PROVIDER: Final[str] = "polar"
# What a card trial unlocks at least, whatever plan will be charged when it ends.
CARD_TRIAL_MIN_TIER: Final[str] = "pro"
SIGNATURE_TOLERANCE_SECONDS: Final[int] = 5 * 60
HANDLED_EVENTS: Final[frozenset[str]] = frozenset(
    {
        "subscription.created",
        "subscription.active",
        "subscription.updated",
        "subscription.canceled",
        "subscription.uncanceled",
        "subscription.revoked",
        "subscription.past_due",
    }
)


def parse_product_ids(raw: str) -> dict[str, tuple[str, str]]:
    """POLAR_PRODUCT_IDS = {"starter": {"month": id, "year": id}, ...} -> {product_id: (tier, interval)}."""
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        logger.error("POLAR_PRODUCT_IDS is not valid JSON")
        return {}
    out: dict[str, tuple[str, str]] = {}
    if not isinstance(data, dict):
        return out
    for tier, by_interval in data.items():
        if not isinstance(by_interval, dict):
            continue
        for interval, product_id in by_interval.items():
            if interval in ("month", "year") and isinstance(product_id, str) and product_id:
                out[product_id] = (str(tier).lower(), interval)
    return out


def _candidate_keys(secret: str) -> list[bytes]:
    keys = [secret.encode()]
    body = secret.removeprefix("whsec_")
    try:
        decoded = base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError):
        decoded = b""
    if decoded and decoded not in keys:
        keys.insert(0, decoded)
    return keys


def verify_signature(secret: str, headers: dict[str, str], body: bytes, now: float | None = None) -> bool:
    """Standard Webhooks: HMAC-SHA256 over "{id}.{timestamp}.{body}", header "v1,<base64>" (space separated)."""
    msg_id = headers.get("webhook-id", "")
    timestamp = headers.get("webhook-timestamp", "")
    signatures = headers.get("webhook-signature", "")
    if not (secret and msg_id and timestamp and signatures):
        return False
    try:
        ts = int(timestamp)
    except ValueError:
        return False
    if abs((now if now is not None else time.time()) - ts) > SIGNATURE_TOLERANCE_SECONDS:
        return False
    signed = f"{msg_id}.{timestamp}.".encode() + body
    provided = [part.split(",", 1)[1] for part in signatures.split() if part.startswith("v1,")]
    for key in _candidate_keys(secret):
        expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
        if any(hmac.compare_digest(expected, p) for p in provided):
            return True
    return False


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def restaurant_id_of(sub: dict[str, Any]) -> str | None:
    meta = sub.get("metadata") or {}
    rid = meta.get("restaurant_id") if isinstance(meta, dict) else None
    return str(rid) if rid else None


def usable_discount(discount: dict[str, Any] | None, now: datetime | None = None) -> bool:
    """Whether a Polar discount can still be redeemed: inside its dates and under its redemption limit.

    Per-customer limits are only known to Polar, which checks them on the payment page.
    """
    if not discount:
        return False
    now = now or datetime.now(UTC)
    starts, ends = _parse_time(discount.get("starts_at")), _parse_time(discount.get("ends_at"))
    if (starts and starts > now) or (ends and ends <= now):
        return False
    limit = discount.get("max_redemptions")
    return limit is None or int(discount.get("redemptions_count") or 0) < int(limit)


def _trial_end(sub: dict[str, Any]) -> str | None:
    end = _parse_time(sub.get("trial_end") or sub.get("current_period_end"))
    return end.isoformat() if end else None


def card_trial_days(created_at: Any, now: datetime | None = None) -> int:
    """Whole days left until 60 days after the restaurant was created (0 when none).

    Rounded down, so the first charge is never later than promised.
    """
    created = _parse_time(created_at)
    if created is None:
        return 0
    left = created + timedelta(days=CARD_TRIAL_DAYS) - (now or datetime.now(UTC))
    return max(0, left.days)


def card_trial_offer_days(row: dict[str, Any], created_at: Any, now: datetime | None = None) -> int:
    """Length of the card trial this restaurant may start now, or 0 when it may not.

    Only while our own free trial is running and Polar has never billed the restaurant.
    """
    now = now or datetime.now(UTC)
    end = _parse_time(row.get("current_period_end"))
    if row.get("status") != "trialing" or row.get("plan_tier") != "free" or row.get("external_subscription_id"):
        return 0
    if end is None or end <= now:
        return 0
    return card_trial_days(created_at, now)


def subscription_update(
    sub: dict[str, Any], products: dict[str, tuple[str, str]], now: datetime | None = None
) -> dict[str, Any] | None:
    """Fields to write on our subscriptions row for this Polar subscription, or None to ignore it.

    active/trialing -> paid tier (a cancel scheduled for period end keeps the tier until then);
    past_due        -> keep the tier, flag the failed payment (Polar retries the charge);
    canceled/unpaid/revoked (billing over) -> back to free in "grace" so the trial-end job takes over.
                        "unpaid" is what Polar reports after the last failed retry.
    """
    product = products.get(str(sub.get("product_id") or ""))
    if product is None:
        return None
    tier, interval = product
    status = str(sub.get("status") or "").lower()
    provider_fields = {
        "payment_provider": PROVIDER,
        "external_subscription_id": str(sub.get("id") or ""),
        "external_customer_id": str((sub.get("customer") or {}).get("id") or sub.get("customer_id") or "") or None,
        "provider_updated_at": (_parse_time(sub.get("modified_at")) or datetime.now(UTC)).isoformat(),
    }
    end = _parse_time(sub.get("current_period_end"))
    if status in ("active", "trialing", "past_due"):
        return {
            **provider_fields,
            # plan_tier is what the restaurant can use now; billed_tier is what Polar charges.
            "plan_tier": max(tier, CARD_TRIAL_MIN_TIER, key=tier_level) if status == "trialing" else tier,
            "billed_tier": tier,
            "card_trial_end": _trial_end(sub) if status == "trialing" else None,
            "status": "active",
            "billing_interval": interval,
            "current_period_end": end.isoformat() if end else None,
            "cancel_at_period_end": bool(sub.get("cancel_at_period_end")),
            "past_due": status == "past_due",
            "lifecycle_notice": None,  # a paying restaurant leaves the trial-end ladder
        }
    if status in ("canceled", "unpaid"):
        return {
            **provider_fields,
            "plan_tier": "free",
            "billed_tier": None,
            "card_trial_end": None,
            "status": "grace",
            "billing_interval": interval,
            "current_period_end": (now or datetime.now(UTC)).isoformat(),
            "cancel_at_period_end": False,
            "past_due": False,
            "lifecycle_notice": None,
        }
    return None  # incomplete, ...: nothing was paid for yet


def owner_notice(before: dict[str, Any] | None, fields: dict[str, Any], polar_status: str) -> str | None:
    """Which email the owner is due when our row changes from `before` to `fields`, or None.

    A card trial ("trialing") gets its own welcome instead of "active"; the caller's once-only key keeps
    later updates of the same trial from repeating it.
    """
    before = before or {}
    was_paid = (
        before.get("payment_provider") == PROVIDER
        and before.get("plan_tier") != "free"
        and before.get("external_subscription_id") == fields.get("external_subscription_id")
    )
    if fields.get("plan_tier") == "free":
        if not was_paid:
            return None
        return "subscription_ended_unpaid" if before.get("past_due") else "subscription_ended"
    if fields.get("past_due"):
        return None if before.get("past_due") else "payment_failed"
    if fields.get("cancel_at_period_end"):
        return None if before.get("cancel_at_period_end") else "subscription_canceling"
    if polar_status == "trialing":
        return "card_welcome"
    if not was_paid and polar_status == "active":
        return "subscription_active"
    return None


def notice_key(kind: str, fields: dict[str, Any]) -> str:
    """What makes one email unique, so two deliveries of the same change send it once."""
    ext = fields.get("external_subscription_id")
    if kind in ("payment_failed", "subscription_canceling"):  # can happen again after recovering
        return f"mail:{kind}:{ext}:{fields.get('provider_updated_at')}"
    return f"mail:{kind}:{ext}"


def unused_time_refund(
    paid_cents: int, refunded_cents: int, period_start: datetime, period_end: datetime, now: datetime
) -> int:
    """Cents to give back for the part of the paid period that has not been used yet.

    Proportional to the remaining time, and never more than what is still refundable on the order.
    """
    total = (period_end - period_start).total_seconds()
    remaining = (period_end - max(now, period_start)).total_seconds()
    if total <= 0 or remaining <= 0 or paid_cents <= 0:
        return 0
    share = int(paid_cents * min(remaining / total, 1.0))
    return max(0, min(share, paid_cents - max(refunded_cents, 0)))
