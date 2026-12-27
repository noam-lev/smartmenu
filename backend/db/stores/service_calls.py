"""Waiter and bill calls."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from db.stores.base import Store


def _since(minutes: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


class ServiceCallStore(Store):
    def _table(self) -> Any:
        return self._client.table("service_calls")

    async def open_calls(self, restaurant_id: str) -> list[dict[str, Any]]:
        def call() -> list[dict[str, Any]]:
            return (
                self._table().select("id,table_number,kind,created_at")
                .eq("restaurant_id", restaurant_id).eq("status", "open")
                .order("created_at").limit(100).execute().data or []
            )

        return await self._run(call)

    async def recent(self, restaurant_id: str, minutes: float) -> list[dict[str, Any]]:
        """Calls of the last minutes, any status (for limits)."""

        def call() -> list[dict[str, Any]]:
            return (
                self._table().select("table_number,kind,status,client_ip_hash,created_at")
                .eq("restaurant_id", restaurant_id).gte("created_at", _since(minutes))
                .limit(500).execute().data or []
            )

        return await self._run(call)

    async def add(self, restaurant_id: str, table_number: int, kind: str, ip_hash: str) -> None:
        def call() -> None:
            self._table().insert({
                "restaurant_id": restaurant_id, "table_number": table_number, "kind": kind,
                "status": "open", "client_ip_hash": ip_hash,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }).execute()

        await self._run(call)

    async def handle(self, restaurant_id: str, call_id: str) -> bool:
        def call() -> bool:
            resp = (
                self._table()
                .update({"status": "handled", "handled_at": datetime.now(timezone.utc).isoformat()})
                .eq("restaurant_id", restaurant_id).eq("id", call_id).eq("status", "open")
                .execute()
            )
            if resp.data:
                return True
            # Handled already (two screens, or a double tap) is not an error.
            found = self._table().select("id").eq("restaurant_id", restaurant_id).eq("id", call_id).limit(1).execute()
            return bool(found.data)

        return await self._run(call)
