"""Pure row -> payload mapping rules (db/mappers.py). No DB involved.

These pin the business rules the diner menu depends on: which modifiers/upsells are
hidden, how min/max overrides combine, and that foreign-tenant data never leaks into a payload.
"""

from __future__ import annotations

from db.mappers import (
    _build_category,
    _build_modifier_group,
    _build_upsell_rule,
    _collect_menu_item_ids_from_restaurant,
    _effective_min_max_select,
    _inject_modifier_groups_into_restaurant,
    _as_list,
    _as_optional_string,
    _as_string_list,
    _first,
    _to_optional_float,
)

R = "rest-1"


def _group(**over: object) -> dict:
    group = {
        "id": "g1",
        "restaurant_id": R,
        "name": "Extras",
        "selection_mode": "multi",
        "min_select": 0,
        "max_select": 2,
        "is_active": True,
        "modifier_options": [
            {"id": "o2", "name": "Bacon", "price_delta": "5", "sort_order": 1},
            {"id": "o1", "name": "Cheese", "price_delta": 3, "sort_order": 0},
        ],
    }
    group.update(over)
    return group


# --- coercion helpers ---------------------------------------------------------------

def test_coercion_helpers_tolerate_bad_input() -> None:
    assert _as_list(None) == [] and _as_list("x") == []
    assert _as_string_list(["a", "", None, 3]) == ["a", "3"]
    assert _as_string_list("not-a-list") == []
    assert _as_optional_string("  hi  ") == "hi"
    assert _as_optional_string("   ") is None and _as_optional_string(5) is None
    assert _first([]) is None and _first([{"a": 1}]) == {"a": 1}
    assert _to_optional_float(None) is None and _to_optional_float("2.5") == 2.5


# --- modifier min/max rules ---------------------------------------------------------

def test_item_override_beats_group_bounds() -> None:
    group = {"min_select": 0, "max_select": 3}
    assert _effective_min_max_select(group, {}) == (0, 3)
    assert _effective_min_max_select(group, {"min_select_override": 1, "max_select_override": 2}) == (1, 2)


def test_max_never_below_min() -> None:
    assert _effective_min_max_select({"min_select": 3, "max_select": 1}, {}) == (3, 3)


def test_missing_bounds_default_to_zero_one() -> None:
    assert _effective_min_max_select({}, {}) == (0, 1)


# --- modifier groups ----------------------------------------------------------------

def test_group_options_sorted_and_priced() -> None:
    built = _build_modifier_group({"modifier_groups": _group(), "sort_order": 4}, R)
    assert built is not None
    assert [o.name for o in built.options] == ["Cheese", "Bacon"]
    assert [o.price_delta for o in built.options] == [3.0, 5.0]
    assert built.sort_order == 4 and built.selection_mode == "multi"


def test_unavailable_options_are_hidden_and_empty_group_dropped() -> None:
    options = [{"id": "o1", "name": "x", "is_available": False}]
    assert _build_modifier_group({"modifier_groups": _group(modifier_options=options)}, R) is None


def test_inactive_group_is_hidden() -> None:
    assert _build_modifier_group({"modifier_groups": _group(is_active=False)}, R) is None


def test_other_restaurants_group_never_leaks() -> None:
    assert _build_modifier_group({"modifier_groups": _group(restaurant_id="rest-2")}, R) is None


def test_unknown_selection_mode_falls_back_to_single() -> None:
    built = _build_modifier_group({"modifier_groups": _group(selection_mode="weird")}, R)
    assert built is not None and built.selection_mode == "single"


# --- upsell rules -------------------------------------------------------------------

def test_upsell_uses_embedded_offer_item() -> None:
    rule = {
        "id": "u1",
        "discount_price": "7",
        "offer_item": {"id": "i2", "name": "Cola", "base_price": 10, "restaurant_id": R},
    }
    built = _build_upsell_rule(rule, R)
    assert built is not None
    assert built.offer_item_snapshot.name == "Cola"
    assert built.offer_item_snapshot.price == 10.0
    assert built.discount_price == 7.0


def test_upsell_offering_another_restaurants_item_is_dropped() -> None:
    rule = {"id": "u1", "offer_item": {"id": "i2", "name": "Cola", "restaurant_id": "rest-2"}}
    assert _build_upsell_rule(rule, R) is None


def test_upsell_without_any_offer_or_id_is_dropped() -> None:
    assert _build_upsell_rule({"id": "u1"}, R) is None
    assert _build_upsell_rule({"offer_item": {"id": "i", "restaurant_id": R}}, R) is None


# --- category -----------------------------------------------------------------------

def test_category_sorts_items_and_normalizes_color() -> None:
    category = {
        "id": "c1",
        "name": "Mains",
        "header_color": "#ABCDEF",
        "menu_items": [
            {"id": "b", "name": "B", "base_price": 2, "sort_order": 1},
            {"id": "a", "name": "A", "base_price": 1, "sort_order": 0},
        ],
    }
    built = _build_category(category, R)
    assert [i.name for i in built.items] == ["A", "B"]
    assert built.header_color is not None and built.header_color.lower() == "#abcdef"


def test_category_ignores_invalid_color() -> None:
    assert _build_category({"id": "c", "name": "x", "header_color": "not-a-color"}, R).header_color is None


# --- graph helpers ------------------------------------------------------------------

def test_collect_ids_dedupes_and_inject_overwrites() -> None:
    restaurant = {
        "menus": [
            {"categories": [{"menu_items": [{"id": "i1"}, {"id": "i2"}, {"id": "i1"}]}]},
            {"categories": [{"menu_items": [{"id": "i3"}, {}]}]},
        ]
    }
    assert _collect_menu_item_ids_from_restaurant(restaurant) == ["i1", "i2", "i3"]
    _inject_modifier_groups_into_restaurant(restaurant, {"i1": [{"x": 1}]})
    items = [i for m in restaurant["menus"] for c in m["categories"] for i in c["menu_items"]]
    assert items[0]["menu_item_modifier_groups"] == [{"x": 1}]
    assert items[1]["menu_item_modifier_groups"] == []
