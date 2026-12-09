"""Compensating cleanup for multi-step restaurant creation.

The Supabase client has no multi-statement transactions, so creation flows
roll back by deleting whatever they created, children first.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def rollback_restaurant(client: Any, restaurant_id: str) -> list[str]:
    """Best-effort delete of a restaurant and everything created for it.

    Returns the names of steps that failed (empty list means clean rollback).
    Never raises, so it is safe to call from an exception handler.
    """
    if not restaurant_id:
        return []
    failures: list[str] = []

    def _step(label: str, fn: Any) -> None:
        try:
            fn()
        except Exception:
            logger.exception("Rollback step %s failed for restaurant %s", label, restaurant_id)
            failures.append(label)

    def _delete(table: str, column: str, value: Any) -> None:
        client.table(table).delete().eq(column, value).execute()

    menu_ids: list[str] = []
    try:
        resp = client.table("menus").select("id").eq("restaurant_id", restaurant_id).execute()
        menu_ids = [str(r["id"]) for r in (resp.data or []) if r.get("id")]
    except Exception:
        logger.exception("Rollback: failed to list menus for restaurant %s", restaurant_id)
        failures.append("list_menus")

    _step("menu_items", lambda: _delete("menu_items", "restaurant_id", restaurant_id))
    for menu_id in menu_ids:
        _step("categories", lambda m=menu_id: _delete("categories", "menu_id", m))
    _step("menus", lambda: _delete("menus", "restaurant_id", restaurant_id))
    _step("subscriptions", lambda: _delete("subscriptions", "restaurant_id", restaurant_id))
    _step("restaurant_members", lambda: _delete("restaurant_members", "restaurant_id", restaurant_id))
    _step("restaurants", lambda: _delete("restaurants", "id", restaurant_id))
    if failures:
        logger.error("Incomplete rollback of restaurant %s: %s", restaurant_id, failures)
    return failures
