"""Owner billing: current plan, start a Polar checkout, open the Polar customer portal.

Open to the restaurant's owners (and superadmins) even after the trial ended, because that is
exactly when they need to pay. Changing plan, cancelling and updating the card happen in Polar's
portal; the webhook (api/routes/webhooks.py) is what updates our subscription row.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from api.dependencies import RestaurantAccessContext, get_accounts, get_current_user, verify_billing_access
from core.config import get_settings
from db.stores.accounts import AccountStore
from services import analytics
from services.billing import PROVIDER, card_trial_offer_days, parse_product_ids, usable_discount
from services.polar_client import PolarClient, PolarError

logger = logging.getLogger(__name__)
router = APIRouter(tags=["owner-billing"])


class CheckoutPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: Literal["starter", "pro", "enterprise"]
    interval: Literal["month", "year"] = "month"


class StartCheckoutPayload(CheckoutPayload):
    trial: bool = False  # add a card now, first charge 60 days after the restaurant was created
    code: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


_TIERS = ("starter", "pro", "enterprise")


def _rank(plan: str, interval: str) -> int:
    """Order of offers: a higher tier always wins; within a tier yearly ranks above monthly."""
    return _TIERS.index(plan) * 2 + (1 if interval == "year" else 0)


def _require_owner(access: RestaurantAccessContext) -> None:
    if str(access.get("role") or "").lower() not in ("owner", "superadmin"):
        raise HTTPException(status_code=403, detail="Only the restaurant owner can manage billing.")


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else None)


def _product_for(plan: str, interval: str) -> str | None:
    for product_id, (tier, ivl) in parse_product_ids(get_settings().polar_product_ids).items():
        if (tier, ivl) == (plan, interval):
            return product_id
    return None


async def _trial_offer_days(
    access: RestaurantAccessContext, sub: dict[str, Any], user_id: str, accounts: AccountStore
) -> int:
    if str(access.get("role") or "").lower() != "owner":
        return 0
    created_at, billed_before = await accounts.card_trial_inputs(str(access["restaurant_id"]), user_id)
    # Polar gives one trial per customer, so an owner who already paid is not offered another.
    return 0 if billed_before else card_trial_offer_days(sub, created_at)


def _in_card_trial(sub: dict[str, Any]) -> bool:
    return bool(sub.get("card_trial_end")) and sub.get("payment_provider") == PROVIDER


# Coupon codes must not be guessable by trying them one after another. Per process, which is enough to
# slow guessing to a crawl. A code already looked up is remembered, so checking it and then paying
# counts once.
_COUPON_TRIES = 5
_COUPON_WINDOW_SECONDS = 60 * 60
_coupon_tries: dict[str, list[float]] = {}
_coupon_seen: dict[tuple[str, str], tuple[float, dict[str, Any] | None]] = {}
_COUPON_CACHE_SECONDS = 10 * 60


class TooManyCoupons(Exception):
    pass


def _coupon_allowed(*keys: str) -> bool:
    """Count one coupon lookup against every key (user, address); False when any of them is used up."""
    cutoff = time.time() - _COUPON_WINDOW_SECONDS
    for key in [k for k, stamps in _coupon_tries.items() if stamps[-1] <= cutoff]:
        del _coupon_tries[key]
    recent = {key: [t for t in _coupon_tries.get(key, []) if t > cutoff] for key in keys}
    if any(len(stamps) >= _COUPON_TRIES for stamps in recent.values()):
        return False
    for key, stamps in recent.items():
        _coupon_tries[key] = [*stamps, time.time()]
    return True


async def _find_coupon(client: PolarClient, code: str, user_id: str, request: Request) -> dict[str, Any] | None:
    now = time.time()
    for key in [k for k, (at, _) in _coupon_seen.items() if now - at >= _COUPON_CACHE_SECONDS]:
        del _coupon_seen[key]
    cached = _coupon_seen.get((user_id, code.casefold()))
    if cached:
        return cached[1]
    if not _coupon_allowed(f"user:{user_id}", f"ip:{_client_ip(request)}"):
        raise TooManyCoupons
    discount = await client.find_discount(code)
    _coupon_seen[(user_id, code.casefold())] = (now, discount)
    return discount


_PRICE_TTL_SECONDS = 600
_price_cache: dict[str, Any] = {"at": 0.0, "key": "", "data": None}


async def _plan_prices(settings: Any) -> dict[str, dict[str, dict[str, int]]]:
    """{plan: {interval: {currency: cents}}} read from Polar, cached for ten minutes."""
    key = f"{settings.polar_server}|{settings.polar_product_ids}"
    if _price_cache["data"] is not None and _price_cache["key"] == key and time.time() - _price_cache["at"] < _PRICE_TTL_SECONDS:
        return _price_cache["data"]
    products = parse_product_ids(settings.polar_product_ids)
    client = PolarClient(settings)
    ids = list(products)
    prices = await asyncio.gather(*(client.get_product_prices(pid) for pid in ids))
    out: dict[str, dict[str, dict[str, int]]] = {}
    for pid, by_currency in zip(ids, prices, strict=True):
        tier, interval = products[pid]
        out.setdefault(tier, {})[interval] = by_currency
    _price_cache.update(at=time.time(), key=key, data=out)
    return out


@router.get("/{restaurant_slug}/billing/prices")
async def get_prices(access: RestaurantAccessContext = Depends(verify_billing_access)) -> dict[str, Any]:
    """The plans' prices exactly as Polar will charge them, so the page never drifts from checkout."""
    _require_owner(access)
    settings = get_settings()
    if not settings.polar_access_token or not settings.polar_product_ids:
        raise HTTPException(status_code=503, detail="Billing is not available yet.")
    try:
        return {"plans": await _plan_prices(settings)}
    except (PolarError, KeyError, ValueError):
        raise HTTPException(status_code=502, detail="Could not load prices.") from None


async def _pending_change(sub: dict[str, Any]) -> dict[str, str] | None:
    """A plan change already scheduled in Polar (a downgrade waiting for the next period), best effort."""
    settings = get_settings()
    sub_id = sub.get("external_subscription_id")
    if sub.get("payment_provider") != PROVIDER or not sub_id or not settings.polar_access_token:
        return None
    try:
        data = await PolarClient(settings).get_subscription(str(sub_id))
    except PolarError:
        return None
    pending = data.get("pending_update") or {}
    target = parse_product_ids(settings.polar_product_ids).get(str(pending.get("product_id") or ""))
    if not target:
        return None
    return {"plan": target[0], "interval": target[1], "applies_at": str(pending.get("applies_at") or "")}


@router.get("/{restaurant_slug}/billing")
async def get_billing(
    access: RestaurantAccessContext = Depends(verify_billing_access),
    user_id: str = Depends(get_current_user),
    accounts: AccountStore = Depends(get_accounts),
) -> dict[str, Any]:
    _require_owner(access)
    sub = await accounts.billing_summary(str(access["restaurant_id"]))
    enabled = bool(get_settings().polar_access_token and get_settings().polar_product_ids)
    offer_days = await _trial_offer_days(access, sub, user_id, accounts) if enabled else 0
    in_trial = _in_card_trial(sub)
    pending = await _pending_change(sub)
    return {
        "pending_change": pending,
        # During a card trial the features are at least Pro, but the plan shown is the one to be charged.
        "plan_tier": (sub.get("billed_tier") if in_trial else None) or access.get("plan_tier"),
        "card_trial_end": sub.get("card_trial_end") if in_trial else None,
        "card_trial_offer": (
            {"days": offer_days, "first_charge_at": (datetime.now(UTC) + timedelta(days=offer_days)).isoformat()}
            if offer_days
            else None
        ),
        "status": access.get("subscription_status"),
        "billing_interval": sub.get("billing_interval"),
        "current_period_end": sub.get("current_period_end"),
        "cancel_at_period_end": bool(sub.get("cancel_at_period_end")),
        "past_due": bool(sub.get("past_due")),
        "managed_by_provider": sub.get("payment_provider") == PROVIDER,
        "billing_enabled": enabled,
    }


class CouponPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


@router.post("/{restaurant_slug}/billing/coupon")
async def check_coupon(
    payload: CouponPayload,
    request: Request,
    access: RestaurantAccessContext = Depends(verify_billing_access),
    user_id: str = Depends(get_current_user),
) -> dict[str, Any]:
    """What a code gives and on which plans, so the owner sees the price before paying."""
    _require_owner(access)
    settings = get_settings()
    if not settings.polar_access_token or not settings.polar_product_ids:
        raise HTTPException(status_code=503, detail="Billing is not available yet.")
    try:
        discount = await _find_coupon(PolarClient(settings), payload.code, user_id, request)
    except TooManyCoupons:
        raise HTTPException(status_code=429, detail="Too many codes tried. Try again in an hour.") from None
    except PolarError:
        raise HTTPException(status_code=502, detail="Could not check the code.") from None
    if not discount or not usable_discount(discount):
        return {"valid": False}
    products = parse_product_ids(settings.polar_product_ids)
    limited = [str(p.get("id")) for p in discount.get("products") or []]
    offers = [f"{tier}:{interval}" for pid, (tier, interval) in products.items() if not limited or pid in limited]
    if not offers:
        return {"valid": False}
    amounts = discount.get("amounts") or (
        {discount["currency"]: discount["amount"]} if discount.get("amount") and discount.get("currency") else {}
    )
    return {
        "valid": True,
        "offers": offers,
        "basis_points": discount.get("basis_points"),
        "amounts": amounts,
        "duration": discount.get("duration"),
        "duration_in_months": discount.get("duration_in_months"),
    }


@router.post("/{restaurant_slug}/billing/checkout")
async def start_checkout(
    payload: StartCheckoutPayload,
    request: Request,
    access: RestaurantAccessContext = Depends(verify_billing_access),
    user_id: str = Depends(get_current_user),
    accounts: AccountStore = Depends(get_accounts),
) -> dict[str, str]:
    _require_owner(access)
    settings = get_settings()
    product_id = _product_for(payload.plan, payload.interval)
    if not product_id or not settings.polar_access_token:
        raise HTTPException(status_code=503, detail="Billing is not available yet.")
    sub = await accounts.billing_summary(str(access["restaurant_id"]))
    if sub.get("payment_provider") == PROVIDER and sub.get("external_subscription_id") and (
        sub.get("status") == "active" and sub.get("plan_tier") != "free"
    ):
        raise HTTPException(
            status_code=409,
            detail="This restaurant already has a paid subscription. Change it from the billing portal.",
        )
    trial_days = 0
    if payload.trial:
        trial_days = await _trial_offer_days(access, sub, user_id, accounts)
        if not trial_days:
            raise HTTPException(status_code=409, detail="The trial offer is no longer available for this restaurant.")
    slug = str(access["restaurant_slug"])
    back = f"{settings.polar_redirect_app_url}/restaurants/{slug}/admin"
    client = PolarClient(settings)
    discount_id = None
    if payload.code:
        try:
            discount = await _find_coupon(client, payload.code, user_id, request)
            discount_id = str(discount["id"]) if discount and usable_discount(discount) else None
        except TooManyCoupons:
            logger.warning("Coupon lookups used up for user %s", user_id)
        except PolarError as exc:
            # The code can still be typed at checkout, so a failed lookup must not block buying.
            logger.warning("Coupon lookup failed: %s %s", exc, exc.detail)

    async def checkout(discount: str | None) -> str:
        return await client.create_checkout(
            product_id=product_id,
            external_customer_id=user_id,
            restaurant_id=str(access["restaurant_id"]),
            success_url=f"{back}?billing=success",
            return_url=back,
            customer_ip=_client_ip(request),
            trial_days=trial_days,
            discount_id=discount,
        )

    try:
        try:
            url = await checkout(discount_id)
        except PolarError:
            if not discount_id:
                raise
            url = await checkout(None)  # expired or wrong-plan coupon: sell without it
    except PolarError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    analytics.capture(user_id, "checkout_started", {"plan": payload.plan, "interval": payload.interval})
    return {"url": url}


@router.post("/{restaurant_slug}/billing/portal")
async def open_portal(
    access: RestaurantAccessContext = Depends(verify_billing_access),
    accounts: AccountStore = Depends(get_accounts),
) -> dict[str, str]:
    _require_owner(access)
    sub = await accounts.billing_summary(str(access["restaurant_id"]))
    customer_id = sub.get("external_customer_id")
    if sub.get("payment_provider") != PROVIDER or not customer_id:
        raise HTTPException(status_code=404, detail="No paid subscription to manage.")
    settings = get_settings()
    try:
        url = await PolarClient(settings).create_portal_url(
            customer_id=str(customer_id),
            return_url=f"{settings.polar_redirect_app_url}/restaurants/{access['restaurant_slug']}/admin",
        )
    except PolarError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    return {"url": url}


@router.post("/{restaurant_slug}/billing/change-plan")
async def change_plan(
    payload: CheckoutPayload,
    access: RestaurantAccessContext = Depends(verify_billing_access),
    accounts: AccountStore = Depends(get_accounts),
) -> dict[str, Any]:
    """Upgrade (charged now, prorated) or downgrade (starts next period) a paid Polar subscription.

    Our subscription row is NOT edited here: Polar's `subscription.updated` webhook is the single writer,
    so the plan only changes once Polar confirms it (immediately for upgrades, at renewal for downgrades).
    Restaurants still on the trial or on a manual plan have no Polar subscription: they use checkout.
    """
    _require_owner(access)
    settings = get_settings()
    sub = await accounts.billing_summary(str(access["restaurant_id"]))
    sub_id = sub.get("external_subscription_id")
    if sub.get("payment_provider") != PROVIDER or not sub_id or sub.get("status") != "active" or sub.get("plan_tier") == "free":
        raise HTTPException(status_code=409, detail="There is no active paid subscription to change.")
    if sub.get("cancel_at_period_end"):
        raise HTTPException(
            status_code=409, detail="The subscription is set to cancel. Resume it from the billing portal first."
        )
    if sub.get("past_due"):
        raise HTTPException(status_code=409, detail="Fix the failed payment before changing plan.")
    target_id = _product_for(payload.plan, payload.interval)
    current_tier = str(sub.get("billed_tier") or sub.get("plan_tier"))
    current_interval = str(sub.get("billing_interval") or "month")
    if not target_id or not settings.polar_access_token or current_tier not in _TIERS:
        raise HTTPException(status_code=503, detail="Billing is not available yet.")
    delta = _rank(payload.plan, payload.interval) - _rank(current_tier, current_interval)
    in_trial = _in_card_trial(sub)
    if delta == 0 and not in_trial:
        raise HTTPException(status_code=400, detail="This is already your current plan.")
    client = PolarClient(settings)
    try:
        live = await client.get_subscription(str(sub_id))
        currency = str(live.get("currency") or "").lower()
        prices = await client.get_product_prices(target_id)
        if currency and currency not in prices:
            raise HTTPException(status_code=409, detail="That plan is not available in your billing currency.")
        if live.get("status") == "trialing":
            # Nothing is charged before the trial ends: the choice only changes what will be charged then.
            if delta == 0:
                if not live.get("pending_update"):
                    raise HTTPException(status_code=400, detail="This is already your current plan.")
                await client.clear_pending_update(str(sub_id))
                return {"result": "scheduled", "applies_at": live.get("trial_end")}
            await client.change_trial_plan(str(sub_id), product_id=target_id)
            return {"result": "scheduled", "applies_at": live.get("trial_end")}
        if delta == 0:
            raise HTTPException(status_code=400, detail="This is already your current plan.")
        if delta > 0:
            if live.get("pending_update"):
                await client.clear_pending_update(str(sub_id))
            await client.change_plan(str(sub_id), product_id=target_id, charge_now=True)
            return {"result": "upgraded"}
        await client.change_plan(str(sub_id), product_id=target_id, charge_now=False)
    except PolarError as exc:
        logger.warning("Plan change failed for %s: %s %s", access.get("restaurant_id"), exc, exc.detail)
        raise HTTPException(status_code=502, detail=str(exc)) from None
    return {"result": "scheduled", "applies_at": live.get("current_period_end")}


@router.post("/{restaurant_slug}/billing/pay-now")
async def pay_now(
    payload: CheckoutPayload,
    access: RestaurantAccessContext = Depends(verify_billing_access),
    accounts: AccountStore = Depends(get_accounts),
) -> dict[str, str]:
    """End a card trial and charge the chosen plan immediately. The webhook updates our row."""
    _require_owner(access)
    settings = get_settings()
    sub = await accounts.billing_summary(str(access["restaurant_id"]))
    sub_id = sub.get("external_subscription_id")
    if not _in_card_trial(sub) or not sub_id:
        raise HTTPException(status_code=409, detail="There is no trial to end.")
    if sub.get("cancel_at_period_end"):
        raise HTTPException(
            status_code=409, detail="The subscription is set to cancel. Resume it from the billing portal first."
        )
    target_id = _product_for(payload.plan, payload.interval)
    if not target_id or not settings.polar_access_token:
        raise HTTPException(status_code=503, detail="Billing is not available yet.")
    client = PolarClient(settings)
    try:
        live = await client.get_subscription(str(sub_id))
        if live.get("status") != "trialing":
            raise HTTPException(status_code=409, detail="There is no trial to end.")
        if live.get("product_id") != target_id:
            # Scheduled first, then the trial is ended: the first charge is then the new plan's full price.
            # (Changing the product "now" during a trial ended it without charging, in the sandbox.)
            await client.change_trial_plan(str(sub_id), product_id=target_id)
        elif live.get("pending_update"):
            await client.clear_pending_update(str(sub_id))
        result = await client.end_trial(str(sub_id))
    except PolarError as exc:
        logger.warning("Pay now failed for %s: %s %s", access.get("restaurant_id"), exc, exc.detail)
        raise HTTPException(status_code=502, detail=str(exc)) from None
    if result.get("status") == "trialing":
        raise HTTPException(status_code=402, detail="The charge did not go through. Check your card and try again.")
    return {"result": "charged"}
