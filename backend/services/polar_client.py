"""Thin async client for the parts of the Polar API we use (checkouts, customer portal, revoke)."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote

import httpx

from core.config import Settings

logger = logging.getLogger(__name__)

_BASES = {"sandbox": "https://sandbox-api.polar.sh", "production": "https://api.polar.sh"}


class PolarError(Exception):
    """Polar is unreachable, misconfigured or refused the request."""

    def __init__(self, message: str, detail: str = "", status_code: int | None = None) -> None:
        super().__init__(message)
        self.detail = detail
        self.status_code = status_code


def order_net(order: dict[str, Any]) -> int:
    """What the order charged before tax. Polar refunds are expressed in this net amount (it adds the tax back)."""
    value = order.get("net_amount")
    return int(value if value is not None else order.get("total_amount") or 0)


def order_refundable(order: dict[str, Any]) -> int:
    """Net cents still refundable on the order, as Polar computes it (falls back to net minus refunded)."""
    value = order.get("refundable_amount")
    if value is not None:
        return max(0, int(value))
    return max(0, order_net(order) - int(order.get("refunded_amount") or 0))


class PolarClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        if not settings.polar_access_token:
            raise PolarError("Billing is not configured.")
        self._base = _BASES.get(settings.polar_server, _BASES["production"])
        self._token = settings.polar_access_token
        self._transport = transport

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        return await self._send("POST", path, body)

    async def _send(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=15, transport=self._transport) as client:
                resp = await client.request(
                    method, f"{self._base}{path}", json=body, headers={"Authorization": f"Bearer {self._token}"}
                )
        except httpx.HTTPError as exc:
            logger.error("Polar request %s failed: %s", path, exc)
            raise PolarError("Could not reach the payment provider.") from exc
        if resp.status_code >= 400:
            logger.error("Polar %s returned %s: %s", path, resp.status_code, resp.text[:300])
            raise PolarError(
                "The payment provider rejected the request.", detail=resp.text[:300], status_code=resp.status_code
            )
        return resp.json() if resp.content else {}

    async def create_checkout(
        self,
        *,
        product_id: str,
        external_customer_id: str,
        restaurant_id: str,
        success_url: str,
        return_url: str,
        customer_email: str | None = None,
        customer_ip: str | None = None,
        trial_days: int = 0,
        discount_id: str | None = None,
    ) -> str:
        body: dict[str, Any] = {
            "products": [product_id],
            "external_customer_id": external_customer_id,
            "metadata": {"restaurant_id": restaurant_id},
            "success_url": success_url,
            "return_url": return_url,
        }
        if trial_days > 0:
            body["trial_interval"] = "day"
            body["trial_interval_count"] = trial_days
        else:
            body["allow_trial"] = False  # "pay now" stays pay now even if a product ever gets a trial
        if discount_id:
            body["discount_id"] = discount_id
        if customer_email:
            body["customer_email"] = customer_email
        if customer_ip:
            body["customer_ip_address"] = customer_ip
        return str((await self._post("/v1/checkouts/", body))["url"])

    async def find_discount(self, code: str) -> dict[str, Any] | None:
        """The discount customers redeem with `code` (needs the discounts:read scope)."""
        data = await self._send("GET", f"/v1/discounts/?query={quote(code)}&limit=100")
        for discount in data.get("items") or []:
            if str(discount.get("code") or "").casefold() == code.casefold():
                return dict(discount)
        return None

    async def list_discounts(self) -> list[dict[str, Any]]:
        """All discounts, newest first (needs the discounts:read scope)."""
        out: list[dict[str, Any]] = []
        for page in range(1, 11):
            data = await self._send("GET", f"/v1/discounts/?limit=100&page={page}&sorting=-created_at")
            out.extend(data.get("items") or [])
            if page >= int((data.get("pagination") or {}).get("max_page") or 1):
                break
        return out

    async def create_discount(self, body: dict[str, Any]) -> dict[str, Any]:
        """Needs the discounts:write scope."""
        return await self._post("/v1/discounts/", body)

    async def delete_discount(self, discount_id: str) -> None:
        """Needs the discounts:write scope."""
        await self._send("DELETE", f"/v1/discounts/{quote(discount_id, safe='')}")

    async def change_trial_plan(self, subscription_id: str, *, product_id: str) -> None:
        """Change what a trialing subscription will be charged for, without charging now.

        "next_period" waits for the end of the trial, so the trial date is kept.
        """
        await self._send(
            "PATCH", f"/v1/subscriptions/{subscription_id}", {"product_id": product_id, "proration_behavior": "next_period"}
        )

    async def end_trial(self, subscription_id: str) -> dict[str, Any]:
        """End the trial and charge the first period right away."""
        return await self._send("PATCH", f"/v1/subscriptions/{subscription_id}", {"trial_end": "now"})

    async def create_portal_url(self, *, customer_id: str, return_url: str) -> str:
        """Pre-authenticated customer portal link; `customer_id` is Polar's own customer id."""
        data = await self._post("/v1/customer-sessions/", {"customer_id": customer_id, "return_url": return_url})
        return str(data["customer_portal_url"])

    async def get_product_prices(self, product_id: str) -> dict[str, int]:
        """{currency: amount in cents} of a product's fixed prices (currency lower-case)."""
        data = await self._send("GET", f"/v1/products/{product_id}", None)  # type: ignore[arg-type]
        out: dict[str, int] = {}
        for price in data.get("prices") or []:
            amount, currency = price.get("price_amount"), price.get("price_currency")
            if isinstance(amount, int) and not isinstance(amount, bool) and isinstance(currency, str) and amount >= 0:
                out[currency.lower()] = amount
        return out

    async def cancel_subscription(self, subscription_id: str, *, immediate: bool) -> None:
        """Cancel at the end of the paid period, or revoke right away (access ends now; no refund is issued)."""
        body = {"revoke": True} if immediate else {"cancel_at_period_end": True}
        await self._send("PATCH", f"/v1/subscriptions/{subscription_id}", body)

    async def change_plan(self, subscription_id: str, *, product_id: str, charge_now: bool) -> dict[str, Any]:
        """Move a subscription to another product.

        Upgrade: applies now, the prorated difference is invoiced immediately ("invoice").
        Downgrade: scheduled for the start of the next period ("next_period"), so the customer keeps what
        they already paid for until then.
        """
        behavior = "invoice" if charge_now else "next_period"
        return await self._send(
            "PATCH", f"/v1/subscriptions/{subscription_id}", {"product_id": product_id, "proration_behavior": behavior}
        )

    async def clear_pending_update(self, subscription_id: str) -> None:
        """Drop a scheduled plan change (e.g. an earlier downgrade the owner just overrode with an upgrade)."""
        await self._send("PATCH", f"/v1/subscriptions/{subscription_id}", {"pending_update": None})

    async def get_subscription(self, subscription_id: str) -> dict[str, Any]:
        return await self._send("GET", f"/v1/subscriptions/{subscription_id}")

    async def latest_paid_order(self, subscription_id: str) -> dict[str, Any] | None:
        """The newest order of this subscription that charged money and can still be refunded (None when none).

        Amounts are net of tax, as Polar's refund API expects. Plan changes create orders with a zero or negative total (proration credits); those are skipped,
        otherwise they would hide the real payment and the refundable amount would read as zero.
        """
        data = await self._send("GET", f"/v1/orders/?subscription_id={subscription_id}&limit=10")
        orders = sorted(data.get("items") or [], key=lambda o: str(o.get("created_at") or ""), reverse=True)
        for order in orders:
            if order.get("status") not in ("paid", "partially_refunded"):
                continue
            if order_net(order) > 0 and order_refundable(order) > 0:
                return dict(order)
        return None

    async def create_refund(self, *, order_id: str, amount_cents: int, comment: str) -> dict[str, Any]:
        """Refund `amount_cents` of an order (Polar treats it as the amount returned to the customer)."""
        return await self._post(
            "/v1/refunds/",
            {"order_id": order_id, "reason": "customer_request", "amount": amount_cents, "comment": comment},
        )
