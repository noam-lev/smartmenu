"""Ordering and tax settings: the owner's form, and the superadmin's country defaults."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from api.dependencies import (
    RestaurantAccessContext,
    get_accounts,
    get_supabase_client,
    verify_restaurant_access,
    verify_superadmin,
)
from api.routes.orders import get_orders
from core.order_pricing import parse_tax_settings
from core.ordering import (
    DEFAULT_REJECT_FROM,
    MAX_REJECT_FROM,
    MAX_TABLES,
    MIN_REJECT_FROM,
    parse_ordering_settings,
    plan_allows_ordering,
)
from db.stores.accounts import AccountStore
from db.stores.orders import OrderStore
from db.stores.platform_flags import PlatformFlagsStore
from db.stores.tax_countries import TaxCountriesStore
from services import analytics

owner_router = APIRouter(tags=["owner"])
superadmin_router = APIRouter(tags=["superadmin"])


def get_tax_countries(client: Client = Depends(get_supabase_client)) -> TaxCountriesStore:
    return TaxCountriesStore(client)


class Channels(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: bool = False
    named: bool = False
    waiter: bool = False


class OrderingBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channels: Channels
    tables: bool | None = None  # omitted: follows the table channel
    waiter_call: bool = False
    auto_accept: bool = False
    table_count: int | None = Field(default=None, ge=1, le=MAX_TABLES)
    table_reject_from: int = Field(default=DEFAULT_REJECT_FROM, ge=MIN_REJECT_FROM, le=MAX_REJECT_FROM)


class TaxBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    mode: Literal["none", "inclusive", "exclusive"]
    rate: float = Field(default=0, ge=0, le=100)
    label: str = Field(default="", max_length=30)


class OrderingSettingsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordering: OrderingBody
    tax: TaxBody
    country: str = Field(default="", pattern=r"^([A-Z]{2})?$")


class TaxCountry(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    code: str = Field(pattern=r"^[A-Z]{2}$")
    mode: Literal["inclusive", "exclusive"]
    rate: float | None = Field(default=None, gt=0, le=100)
    label: str = Field(default="", max_length=30)


class TaxCountriesBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    countries: list[TaxCountry] = Field(min_length=1, max_length=250)


async def _view(
    restaurant_id: str,
    store: OrderStore,
    accounts: AccountStore,
    client: Client,
    countries: TaxCountriesStore,
) -> dict[str, Any]:
    settings = await store.settings(restaurant_id)
    sub_status, plan_tier = await accounts.subscription_status(restaurant_id)
    flags = await PlatformFlagsStore(client).flags()
    prefs = parse_ordering_settings(settings)
    tax = parse_tax_settings(settings)
    return {
        "allowed": plan_allows_ordering(
            plan_tier or "free", sub_status, free_gets_pro=flags["free_gets_pro_ordering"]
        ),
        "ordering": {
            "channels": {c: getattr(prefs, c) for c in ("table", "named", "waiter")},
            "tables": prefs.tables,
            "waiter_call": prefs.waiter_call,
            "auto_accept": prefs.auto_accept,
            "table_count": prefs.table_count,
            "table_reject_from": prefs.table_reject_from,
        },
        "tax": {"mode": tax.mode, "rate": float(tax.rate), "label": tax.label},
        "country": str(settings.get("country") or ""),
        "tax_countries": await countries.all(),
    }


@owner_router.get("/{restaurant_slug}/ordering-settings")
async def get_ordering_settings(
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    store: OrderStore = Depends(get_orders),
    accounts: AccountStore = Depends(get_accounts),
    client: Client = Depends(get_supabase_client),
    countries: TaxCountriesStore = Depends(get_tax_countries),
) -> dict[str, Any]:
    return await _view(access["restaurant_id"], store, accounts, client, countries)


@owner_router.put("/{restaurant_slug}/ordering-settings")
async def put_ordering_settings(
    body: OrderingSettingsBody,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    store: OrderStore = Depends(get_orders),
    accounts: AccountStore = Depends(get_accounts),
    client: Client = Depends(get_supabase_client),
    countries: TaxCountriesStore = Depends(get_tax_countries),
) -> dict[str, Any]:
    tax = body.tax
    if tax.mode != "none" and tax.rate <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "tax_rate_required", "message": "Enter the tax rate."},
        )
    await store.save_preferences(
        access["restaurant_id"],
        {
            "ordering": body.ordering.model_dump(),
            "tax": None if tax.mode == "none" else tax.model_dump(),
            "country": body.country or None,
        },
    )
    prefs = body.ordering
    analytics.capture(access["user_id"], "ordering_settings_saved", {
        "restaurant_id": access["restaurant_id"],
        "enabled": any(prefs.channels.model_dump().values()),
        **{f"channel_{name}": on for name, on in prefs.channels.model_dump().items()},
        "waiter_call": prefs.waiter_call,
        "auto_accept": prefs.auto_accept,
    })
    return await _view(access["restaurant_id"], store, accounts, client, countries)


@superadmin_router.get("/tax-countries")
async def get_country_defaults(
    _user_id: str = Depends(verify_superadmin),
    countries: TaxCountriesStore = Depends(get_tax_countries),
) -> dict[str, Any]:
    return {"countries": await countries.all()}


@superadmin_router.put("/tax-countries")
async def put_country_defaults(
    body: TaxCountriesBody,
    _user_id: str = Depends(verify_superadmin),
    countries: TaxCountriesStore = Depends(get_tax_countries),
) -> dict[str, Any]:
    rows = [c.model_dump() for c in body.countries]
    if len({r["code"] for r in rows}) != len(rows):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate country code.")
    try:
        await countries.save(rows)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not save. Run the platform_settings migration first.",
        ) from exc
    return {"countries": rows}
