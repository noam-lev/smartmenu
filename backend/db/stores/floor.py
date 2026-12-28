"""The dining room: open table visits, their orders, serving and closing."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from db.stores.orders import _ORDER_COLUMNS, OrderStore

STALE_AFTER = timedelta(hours=12)  # as in attach_table_session()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FloorStore(OrderStore):
    async def open_sessions(self, restaurant_id: str) -> list[dict[str, Any]]:
        """Open visits, each with its orders; forgotten ones (quiet for 12 hours) are left out."""
        return await self._run(self._open_sessions_sync, restaurant_id)

    def _open_sessions_sync(self, restaurant_id: str) -> list[dict[str, Any]]:
        sessions = (
            self._client.table("table_sessions")
            .select("id,table_number,opened_at,closed_at")
            .eq("restaurant_id", restaurant_id)
            .is_("closed_at", "null")
            .limit(500)
            .execute()
            .data
            or []
        )
        if not sessions:
            return []
        orders = (
            self._client.table("orders")
            .select(f"{_ORDER_COLUMNS},table_session_id")
            .eq("restaurant_id", restaurant_id)
            .in_("table_session_id", [str(s["id"]) for s in sessions])
            .order("display_number")
            .limit(1000)
            .execute()
            .data
            or []
        )
        by_session: dict[str, list[dict[str, Any]]] = {}
        for order in self._with_lines(orders):
            by_session.setdefault(str(order["table_session_id"]), []).append(order)
        cutoff = datetime.now(timezone.utc) - STALE_AFTER
        result = []
        for session in sessions:
            own = by_session.get(str(session["id"]), [])
            latest = max([session["opened_at"], *(o["created_at"] for o in own)], key=datetime.fromisoformat)
            if datetime.fromisoformat(latest) >= cutoff:
                result.append({**session, "orders": own})
        return sorted(result, key=lambda s: s["table_number"])

    async def order_state(self, restaurant_id: str, order_id: str) -> dict[str, Any] | None:
        def call() -> dict[str, Any] | None:
            rows = (
                self._client.table("orders").select("id,status,served_at")
                .eq("restaurant_id", restaurant_id).eq("id", order_id).limit(1).execute().data
            )
            return rows[0] if rows else None

        return await self._run(call)

    async def mark_served(self, restaurant_id: str, order_ids: list[str]) -> None:
        def call() -> None:
            (self._client.table("orders").update({"served_at": _now()})
             .eq("restaurant_id", restaurant_id).in_("id", order_ids).execute())

        await self._run(call)

    async def close_session(
        self, restaurant_id: str, session_id: str, table_number: int, total: float, actor_id: str
    ) -> None:
        """Close the visit and whatever that table was still calling for."""

        def call() -> None:
            (self._client.table("table_sessions")
             .update({"closed_at": _now(), "closed_by": actor_id, "total": total})
             .eq("restaurant_id", restaurant_id).eq("id", session_id).execute())
            (self._client.table("service_calls")
             .update({"status": "handled", "handled_at": _now()})
             .eq("restaurant_id", restaurant_id).eq("table_number", table_number)
             .eq("status", "open").execute())

        await self._run(call)
