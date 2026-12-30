"""Pure functions that turn PostgREST rows into API payload models.

No I/O here: everything takes plain dicts and returns models, so it is unit-testable
without a database. Row-coercion helpers (`_as_*`, `_first`, ...) live here too.
"""

from __future__ import annotations

from typing import Any

from core.colors import normalize_hex_color
from core.currencies import DEFAULT_CURRENCY
from models.schemas import (
    CategoryResponse,
    MenuItemResponse,
    MenuPayload,
    MenuResponse,
    ModifierGroupResponse,
    ModifierOptionResponse,
    OfferItemSnapshotResponse,
    RestaurantResponse,
    UpsellRuleResponse,
    VariantResponse,
)


def _collect_menu_item_ids_from_restaurant(restaurant: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    for menu in _as_list(restaurant.get("menus")):
        for category in _as_list(menu.get("categories")):
            for item in _as_list(category.get("menu_items")):
                item_id = str(item.get("id") or "")
                if item_id and item_id not in seen:
                    seen.add(item_id)
                    ids.append(item_id)
    return ids


def _inject_modifier_groups_into_restaurant(
    restaurant: dict[str, Any],
    by_item_id: dict[str, list[dict[str, Any]]],
) -> None:
    for menu in _as_list(restaurant.get("menus")):
        for category in _as_list(menu.get("categories")):
            for item in _as_list(category.get("menu_items")):
                item_id = str(item.get("id") or "")
                item["menu_item_modifier_groups"] = by_item_id.get(item_id, [])


def _build_menu_payload(
    restaurant: dict[str, Any],
    menu: dict[str, Any],
) -> MenuPayload:
    settings = _as_dict(restaurant.get("settings"))
    restaurant_id = str(restaurant.get("id") or "")
    banner_url = _as_optional_string(restaurant.get("banner_url"))
    if banner_url is None:
        banner_url = _as_optional_string(settings.get("banner_image_url"))

    return MenuPayload(
        restaurant=RestaurantResponse(
            name=str(restaurant.get("name") or ""),
            slug=str(restaurant.get("slug") or ""),
            theme_color=str(settings.get("theme_color") or "#111827"),
            currency=str(settings.get("currency") or DEFAULT_CURRENCY),
            banner_url=banner_url,
            banner_image_url=banner_url,
            default_locale=settings.get("default_locale"),
            translations=_as_optional_dict(settings.get("translations")),
            settings=settings,
        ),
        menu=MenuResponse(
            id=str(menu.get("id") or ""),
            name=str(menu.get("name") or ""),
            slug=str(menu.get("slug") or "main-menu"),
            last_updated=str(menu.get("updated_at") or ""),
            translations=_as_optional_dict(menu.get("translations")),
            categories=[
                _build_category(category, restaurant_id)
                for category in sorted(
                    _as_list(menu.get("categories")),
                    key=lambda row: (
                        int(row.get("sort_order") or 0),
                        str(row.get("id") or ""),
                    ),
                )
            ],
        ),
    )


def _build_category(
    category: dict[str, Any],
    restaurant_id: str,
) -> CategoryResponse:
    raw_color = category.get("header_color")
    header_color = normalize_hex_color(str(raw_color)) if raw_color else None

    return CategoryResponse(
        id=str(category.get("id") or ""),
        name=str(category.get("name") or ""),
        sort_order=int(category.get("sort_order") or 0),
        header_color=header_color,
        translations=_as_optional_dict(category.get("translations")),
        items=[
            _build_menu_item(item, restaurant_id)
            for item in sorted(
                _as_list(category.get("menu_items")),
                key=lambda row: (
                    int(row.get("sort_order") or 0),
                    str(row.get("id") or ""),
                ),
            )
        ],
    )


def _effective_min_max_select(
    group: dict[str, Any],
    assignment: dict[str, Any],
) -> tuple[int, int]:
    min_select = assignment.get("min_select_override")
    if min_select is None:
        min_select = group.get("min_select")
    max_select = assignment.get("max_select_override")
    if max_select is None:
        max_select = group.get("max_select")
    min_val = int(min_select if min_select is not None else 0)
    max_val = int(max_select if max_select is not None else 1)
    if max_val < min_val:
        max_val = min_val
    return min_val, max_val


def _build_modifier_option(option: dict[str, Any]) -> ModifierOptionResponse | None:
    if not bool(option.get("is_available", True)):
        return None
    option_id = str(option.get("id") or "")
    if not option_id:
        return None
    return ModifierOptionResponse(
        id=option_id,
        name=str(option.get("name") or ""),
        price_delta=_to_float(option.get("price_delta")),
        is_default=bool(option.get("is_default")),
        is_available=True,
        sort_order=int(option.get("sort_order") or 0),
        translations=_as_optional_dict(option.get("translations")),
    )


def _build_modifier_group(
    assignment: dict[str, Any],
    restaurant_id: str,
) -> ModifierGroupResponse | None:
    group = _as_dict(assignment.get("modifier_groups"))
    if not group:
        return None
    if not bool(group.get("is_active", True)):
        return None
    group_restaurant_id = str(group.get("restaurant_id") or "")
    if group_restaurant_id and group_restaurant_id != restaurant_id:
        return None

    group_id = str(group.get("id") or "")
    if not group_id:
        return None

    min_select, max_select = _effective_min_max_select(group, assignment)
    options = [
        built
        for built in (
            _build_modifier_option(row)
            for row in sorted(
                _as_list(group.get("modifier_options")),
                key=lambda row: (
                    int(row.get("sort_order") or 0),
                    str(row.get("id") or ""),
                ),
            )
        )
        if built is not None
    ]
    if not options:
        return None

    selection_mode = str(group.get("selection_mode") or "single").strip().lower()
    if selection_mode not in ("single", "multi"):
        selection_mode = "single"

    return ModifierGroupResponse(
        id=group_id,
        name=str(group.get("name") or ""),
        selection_mode=selection_mode,
        min_select=min_select,
        max_select=max_select,
        sort_order=int(assignment.get("sort_order") or 0),
        options=options,
        translations=_as_optional_dict(group.get("translations")),
    )


def _build_modifier_groups(
    item: dict[str, Any],
    restaurant_id: str,
) -> list[ModifierGroupResponse]:
    return [
        built
        for built in (
            _build_modifier_group(row, restaurant_id)
            for row in sorted(
                _as_list(item.get("menu_item_modifier_groups")),
                key=lambda row: (
                    int(row.get("sort_order") or 0),
                    str(row.get("id") or ""),
                ),
            )
        )
        if built is not None
    ]


def _build_menu_item(item: dict[str, Any], restaurant_id: str) -> MenuItemResponse:
    metadata = _as_dict(item.get("metadata"))

    return MenuItemResponse(
        id=str(item.get("id") or ""),
        name=str(item.get("name") or ""),
        description=str(item.get("description") or ""),
        base_price=_to_float(item.get("base_price")),
        is_available=bool(item.get("is_available")),
        is_visible=item.get("is_visible") is not False,
        sort_order=int(item.get("sort_order") or 0),
        image_url=_as_optional_string(item.get("image_url")),
        tags=_as_string_list(metadata.get("tags")),
        metadata=metadata,
        translations=_as_optional_dict(item.get("translations")),
        variants=[_build_variant(variant) for variant in _sorted_variants(item.get("item_variants"))],
        modifier_groups=_build_modifier_groups(item, restaurant_id),
        upsell_rules=[
            rule
            for rule in (
                _build_upsell_rule(row, restaurant_id)
                for row in _as_list(item.get("upsell_rules"))
            )
            if rule is not None
        ],
    )


def _sorted_variants(rows: Any) -> list[dict[str, Any]]:
    """Sizes from cheapest to most expensive; the first one is the default everywhere."""
    return sorted(_as_list(rows), key=lambda v: (_to_float(v.get("price")), str(v.get("name") or "")))


def _build_variant(variant: dict[str, Any]) -> VariantResponse:
    return VariantResponse(
        id=str(variant.get("id") or ""),
        name=str(variant.get("name") or ""),
        price=_to_float(variant.get("price")),
        translations=_as_optional_dict(variant.get("translations")),
    )


def _build_upsell_rule(
    rule: dict[str, Any],
    restaurant_id: str,
) -> UpsellRuleResponse | None:
    snapshot = _as_dict(rule.get("offer_item_snapshot"))
    offer_item = _as_dict(rule.get("offer_item"))
    offer_item_restaurant_id = str(offer_item.get("restaurant_id") or "")

    if offer_item and offer_item_restaurant_id != restaurant_id:
        return None

    if not snapshot and offer_item:
        snapshot = {
            "id": offer_item.get("id"),
            "name": offer_item.get("name"),
            "image_url": offer_item.get("image_url"),
            "price": offer_item.get("base_price"),
            "translations": offer_item.get("translations"),
        }

    if not snapshot and rule.get("offer_item_id"):
        snapshot = {
            "id": rule.get("offer_item_id"),
            "name": "",
            "image_url": "",
            "price": rule.get("discount_price"),
        }

    if not snapshot:
        return None

    rule_id = str(rule.get("id") or "")
    if not rule_id:
        return None

    return UpsellRuleResponse(
        offer_hidden=offer_item.get("is_visible") is False,
        id=rule_id,
        offer_item_snapshot=OfferItemSnapshotResponse(
            id=str(snapshot.get("id") or ""),
            name=str(snapshot.get("name") or ""),
            image_url=_as_optional_string(snapshot.get("image_url")),
            price=_to_float(snapshot.get("price")),
            translations=_as_optional_dict(snapshot.get("translations")),
        ),
        custom_message=str(rule.get("custom_message") or ""),
        discount_price=_to_optional_float(rule.get("discount_price")),
        translations=_as_optional_dict(rule.get("translations")),
    )


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_optional_dict(value: Any) -> dict[str, Any] | None:
    return value if isinstance(value, dict) else None


def _as_optional_string(value: Any) -> str | None:
    if isinstance(value, str):
        trimmed = value.strip()
        return trimmed or None
    return None


def _as_list(value: Any) -> list[dict[str, Any]]:
    return value if isinstance(value, list) else []


def _as_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []

    return [str(item) for item in value if item]


def _first(value: list[dict[str, Any]]) -> dict[str, Any] | None:
    return value[0] if value else None


def _to_float(value: Any) -> float:
    return float(value or 0)


def _to_optional_float(value: Any) -> float | None:
    return float(value) if value is not None else None
