"""Superadmin: list, create and delete discount codes. Polar is the only store; nothing is kept in our DB."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import AwareDatetime, BaseModel, Field, model_validator

from api.dependencies import verify_superadmin
from core.config import Settings, get_settings
from services.billing import parse_product_ids, usable_discount
from services.polar_client import PolarClient, PolarError

router = APIRouter(tags=["superadmin"])


class CouponCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    # Polar accepts 3-256 alphanumeric characters.
    code: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9]+$")
    type: Literal["percentage", "fixed"]
    percent: float | None = Field(default=None, gt=0, le=100)
    # Minor units (cents / agorot) per currency, for fixed discounts.
    amounts: dict[Literal["usd", "ils"], int] | None = None
    duration: Literal["once", "forever", "repeating"]
    duration_in_months: int | None = Field(default=None, ge=1, le=999)
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    max_redemptions: int | None = Field(default=None, ge=1, le=1_000_000)
    max_redemptions_per_customer: int | None = Field(default=None, ge=1, le=1_000_000)
    # "tier:interval" of the plans it applies to; empty = all.
    products: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> CouponCreate:
        if self.type == "percentage" and self.percent is None:
            raise ValueError("A percentage coupon needs a percent.")
        if self.type == "fixed" and (not self.amounts or any(v <= 0 for v in self.amounts.values())):
            raise ValueError("A fixed coupon needs a positive amount.")
        if (self.duration == "repeating") != (self.duration_in_months is not None):
            raise ValueError("Set the number of months for a repeating coupon only.")
        if self.ends_at and self.ends_at <= datetime.now(UTC):
            raise ValueError("The expiry date has already passed.")
        if self.ends_at and self.starts_at and self.ends_at <= self.starts_at:
            raise ValueError("The expiry date must be after the start date.")
        return self


def get_polar(settings: Settings = Depends(get_settings)) -> PolarClient:
    try:
        return PolarClient(settings)
    except PolarError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


def _plans(settings: Settings) -> dict[str, str]:
    """{product_id: "tier:interval"}."""
    return {pid: f"{tier}:{interval}" for pid, (tier, interval) in parse_product_ids(settings.polar_product_ids).items()}


def _failed(exc: PolarError, scope: str) -> HTTPException:
    if exc.status_code in (401, 403):
        detail = f"POLAR_ACCESS_TOKEN is missing the {scope} permission."
    else:
        detail = f"{exc} {exc.detail}".strip()
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail)


def _view(discount: dict[str, Any], plans: dict[str, str]) -> dict[str, Any]:
    products = [p.get("id") for p in discount.get("products") or []]
    keys = (
        "id", "name", "code", "type", "basis_points", "amounts", "duration", "duration_in_months",
        "starts_at", "ends_at", "max_redemptions", "max_redemptions_per_customer", "redemptions_count",
    )
    out = {k: discount.get(k) for k in keys}
    # A fixed discount created with a single currency comes back as amount/currency.
    if not out["amounts"] and discount.get("amount") is not None and discount.get("currency"):
        out["amounts"] = {discount["currency"]: discount["amount"]}
    out["products"] = [plans.get(str(pid), str(pid)) for pid in products]
    out["usable"] = usable_discount(discount)
    return out


@router.get("/coupons")
async def list_coupons(
    _user_id: str = Depends(verify_superadmin),
    settings: Settings = Depends(get_settings),
    polar: PolarClient = Depends(get_polar),
) -> dict[str, Any]:
    plans = _plans(settings)
    try:
        items = await polar.list_discounts()
    except PolarError as exc:
        raise _failed(exc, "discounts:read") from exc
    return {"coupons": [_view(d, plans) for d in items], "plans": sorted(plans.values())}


@router.post("/coupons", status_code=status.HTTP_201_CREATED)
async def create_coupon(
    payload: CouponCreate,
    _user_id: str = Depends(verify_superadmin),
    settings: Settings = Depends(get_settings),
    polar: PolarClient = Depends(get_polar),
) -> dict[str, Any]:
    plans = _plans(settings)
    by_plan = {plan: pid for pid, plan in plans.items()}
    unknown = [p for p in payload.products if p not in by_plan]
    if unknown:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown plan: {', '.join(unknown)}")
    body = payload.model_dump(mode="json", exclude_none=True, exclude={"percent", "amounts", "products"})
    if payload.type == "percentage" and payload.percent is not None:
        body["basis_points"] = max(1, round(payload.percent * 100))
    else:
        body["amounts"] = payload.amounts
    if payload.products:
        body["products"] = [by_plan[p] for p in payload.products]
    try:
        created = await polar.create_discount(body)
    except PolarError as exc:
        raise _failed(exc, "discounts:write") from exc
    return _view(created, plans)


@router.delete("/coupons/{discount_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_coupon(
    discount_id: str,
    _user_id: str = Depends(verify_superadmin),
    polar: PolarClient = Depends(get_polar),
) -> None:
    try:
        await polar.delete_discount(discount_id)
    except PolarError as exc:
        raise _failed(exc, "discounts:write") from exc
