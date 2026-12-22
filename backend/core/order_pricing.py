"""Server-side order pricing (pure functions). The client never sends prices."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final

from core.menu_localize import _localized_string

_ZERO_DECIMAL: Final[frozenset[str]] = frozenset({"JPY", "KRW", "CLP"})
TAX_MODES: Final[tuple[str, ...]] = ("none", "inclusive", "exclusive")


class OrderError(Exception):
    """The order cannot be accepted; `code` is stable and shown to clients."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def money(value: object, currency: str) -> Decimal:
    step = Decimal("1") if currency in _ZERO_DECIMAL else Decimal("0.01")
    return Decimal(str(value or 0)).quantize(step, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class TaxSettings:
    mode: str = "none"
    rate: Decimal = Decimal("0")
    label: str = ""


def parse_tax_settings(settings: object) -> TaxSettings:
    raw = settings.get("tax") if isinstance(settings, dict) else None
    if not isinstance(raw, dict) or raw.get("mode") not in ("inclusive", "exclusive"):
        return TaxSettings()
    rate = raw.get("rate")
    if not isinstance(rate, (int, float)) or isinstance(rate, bool) or not 0 < rate <= 100:
        return TaxSettings()
    return TaxSettings(mode=raw["mode"], rate=Decimal(str(rate)), label=str(raw.get("label") or "")[:30])


def apply_tax(subtotal: Decimal, tax: TaxSettings, currency: str) -> tuple[Decimal, Decimal]:
    """(tax_amount, total). Inclusive: the tax is already inside the prices."""
    if tax.mode == "exclusive":
        amount = money(subtotal * tax.rate / 100, currency)
        return amount, subtotal + amount
    if tax.mode == "inclusive":
        return money(subtotal - subtotal / (1 + tax.rate / 100), currency), subtotal
    return money(0, currency), subtotal


@dataclass(frozen=True)
class RequestedLine:
    item_id: str
    quantity: int
    variant_id: str | None = None
    option_ids: tuple[str, ...] = ()
    notes: str = ""
    upsell: bool = False  # added from an upsell offer (discounted when a matching rule exists)


@dataclass(frozen=True)
class Catalog:
    """Rows of the items being ordered, as read from the database."""

    items: dict[str, dict[str, Any]]
    variants: dict[str, list[dict[str, Any]]]  # item id -> rows
    groups: dict[str, list[dict[str, Any]]]  # item id -> group rows (min/max already effective)
    options: dict[str, list[dict[str, Any]]]  # group id -> rows
    upsells: list[dict[str, Any]] = field(default_factory=list)


def price_lines(
    requested: list[RequestedLine], catalog: Catalog, *, currency: str, locale: str
) -> list[dict[str, Any]]:
    """Order-line rows with names and prices snapshotted in the restaurant's language."""
    quantities: dict[str, int] = {}
    for line in requested:
        quantities[line.item_id] = quantities.get(line.item_id, 0) + line.quantity
    discounts_used: dict[str, int] = {}

    def name_of(row: dict[str, Any]) -> str:
        return _localized_string(row.get("name"), row.get("translations"), locale, "name") or "?"

    out: list[dict[str, Any]] = []
    for line in requested:
        item = catalog.items.get(line.item_id)
        if item is None:
            raise OrderError("item_unavailable", "A dish in your order is no longer available.")

        variants = catalog.variants.get(line.item_id, [])
        variant: dict[str, Any] | None = None
        if line.variant_id:
            variant = next((v for v in variants if str(v["id"]) == line.variant_id), None)
            if variant is None:
                raise OrderError("item_unavailable", "A dish in your order has changed.")
        elif variants:
            variant = variants[0]
        base = Decimal(str((variant or {}).get("price", item.get("base_price")) or 0))

        chosen = set(line.option_ids)
        snapshot: list[dict[str, Any]] = []
        delta = Decimal("0")
        for group in catalog.groups.get(line.item_id, []):
            options = [o for o in catalog.options.get(str(group["id"]), []) if o.get("is_available", True)]
            if not options:
                continue
            picked = [o for o in options if str(o["id"]) in chosen]
            low = min(int(group.get("min_select") or 0), len(options))
            high = 1 if group.get("selection_mode") == "single" else int(group.get("max_select") or 0)
            if len(picked) < low or len(picked) > max(high, low):
                raise OrderError("invalid_options", f"Check the choices for {name_of(item)}.")
            for option in picked:
                chosen.discard(str(option["id"]))
                price = Decimal(str(option.get("price_delta") or 0))
                delta += price
                snapshot.append(
                    {"group": name_of(group), "option": name_of(option), "price_delta": float(price)}
                )
        if chosen:
            raise OrderError("invalid_options", f"Check the choices for {name_of(item)}.")

        unit = money(base + delta, currency)
        quantity = line.quantity
        rows: list[tuple[int, Decimal]] = []
        if line.upsell and not snapshot:
            rule = next(
                (
                    r for r in catalog.upsells
                    if str(r.get("offer_item_id")) == line.item_id
                    and r.get("discount_price") is not None
                    and str(r.get("trigger_item_id")) in quantities
                ),
                None,
            )
            if rule is not None:
                # One discounted unit per trigger dish in the order.
                allowed = quantities[str(rule["trigger_item_id"])] - discounts_used.get(line.item_id, 0)
                discounted = max(0, min(quantity, allowed))
                if discounted:
                    discounts_used[line.item_id] = discounts_used.get(line.item_id, 0) + discounted
                    rows.append((discounted, money(rule["discount_price"], currency)))
                    quantity -= discounted
        if quantity:
            rows.append((quantity, unit))

        for count, price in rows:
            out.append(
                {
                    "menu_item_id": line.item_id,
                    "variant_id": str(variant["id"]) if variant else None,
                    "variant_name": (
                        str(variant.get("name") or "") if variant and len(variants) > 1 else ""
                    ),
                    "quantity": count,
                    "unit_price": float(price),
                    "line_total": float(money(price * count, currency)),
                    "name_snapshot": name_of(item),
                    "modifier_snapshot": snapshot,
                    "notes": line.notes,
                }
            )
    return out
