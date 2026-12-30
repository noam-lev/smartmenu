"""Data access for Polar billing webhooks."""

from __future__ import annotations

from typing import Any

from postgrest.exceptions import APIError

from db.mappers import _first
from db.stores.base import Store


class BillingStore(Store):
    async def claim_event(self, event_id: str, event_type: str) -> bool:
        """Record a webhook delivery; False when this event id was already processed."""
        return await self._run(self._claim_event_sync, event_id, event_type)

    def _claim_event_sync(self, event_id: str, event_type: str) -> bool:
        seen = self._client.table("billing_events").select("event_id").eq("event_id", event_id).limit(1).execute()
        if seen.data:
            return False
        try:
            self._client.table("billing_events").insert({"event_id": event_id, "event_type": event_type}).execute()
        except APIError as exc:
            if str(getattr(exc, "code", "")) == "23505" or "duplicate" in str(exc).lower():
                return False
            raise
        return True

    async def release_event(self, event_id: str) -> None:
        """Forget a delivery whose processing failed so Polar's retry is handled."""
        await self._run(lambda: self._client.table("billing_events").delete().eq("event_id", event_id).execute())

    async def apply_subscription(
        self, restaurant_id: str | None, external_subscription_id: str, fields: dict[str, Any]
    ) -> str:
        """Write `fields` on the matching subscription row; returns 'applied', 'stale' or 'unknown'."""
        result, _ = await self._run(self._apply_sync, restaurant_id, external_subscription_id, fields)
        return result

    async def apply_subscription_detail(
        self, restaurant_id: str | None, external_subscription_id: str, fields: dict[str, Any]
    ) -> tuple[str, str | None]:
        """Like apply_subscription, plus the restaurant id when this write is the first failed payment
        (past_due went from false to true), so the caller can email the owner exactly once."""
        return await self._run(self._apply_sync, restaurant_id, external_subscription_id, fields)

    async def owner_of_subscription(
        self, restaurant_id: str | None, external_subscription_id: str
    ) -> tuple[str, str] | None:
        """(owner user id, restaurant id) behind a Polar subscription, or None."""
        return await self._run(self._owner_sync, restaurant_id, external_subscription_id)

    def _owner_sync(self, restaurant_id: str | None, ext_id: str) -> tuple[str, str] | None:
        table = self._client.table
        if not restaurant_id:
            row = _first(
                table("subscriptions")
                .select("restaurant_id")
                .eq("payment_provider", "polar")
                .eq("external_subscription_id", ext_id)
                .limit(1)
                .execute()
                .data
                or []
            )
            restaurant_id = str(row["restaurant_id"]) if row else None
        if not restaurant_id:
            return None
        member = _first(
            table("restaurant_members")
            .select("user_id")
            .eq("restaurant_id", restaurant_id)
            .eq("role", "owner")
            .limit(1)
            .execute()
            .data
            or []
        )
        return (str(member["user_id"]), restaurant_id) if member else None

    def _apply_sync(self, restaurant_id: str | None, ext_id: str, fields: dict[str, Any]) -> tuple[str, str | None]:
        table = self._client.table
        by_ext = _first(
            table("subscriptions")
            .select("*")
            .eq("payment_provider", "polar")
            .eq("external_subscription_id", ext_id)
            .limit(1)
            .execute()
            .data
            or []
        )
        row = by_ext
        if row is None and restaurant_id:
            row = _first(
                table("subscriptions")
                .select("*")
                .eq("restaurant_id", restaurant_id)
                .order("created_at", desc=True)
                .limit(1)
                .execute()
                .data
                or []
            )
        if row is None:
            if not restaurant_id:
                return "unknown", None
            table("subscriptions").insert({"restaurant_id": restaurant_id, **fields}).execute()
            return "applied", (restaurant_id if fields.get("past_due") else None)
        # A different Polar subscription already owns this row: only a live one may take it over.
        other = row.get("external_subscription_id") and row["external_subscription_id"] != ext_id
        if other and fields.get("status") != "active":
            return "stale", None
        last = row.get("provider_updated_at")
        new = fields.get("provider_updated_at")
        if not other and last and new and str(new) < str(last):
            return "stale", None
        table("subscriptions").update(fields).eq("id", row["id"]).execute()
        # Paying brings back a menu the trial-end job took offline (an admin's own deactivation is left alone).
        if fields.get("status") == "active" and row.get("lifecycle_notice") in ("offline", "purge_warn"):
            table("restaurants").update({"is_active": True}).eq("id", row["restaurant_id"]).execute()
        newly_past_due = bool(fields.get("past_due")) and not row.get("past_due")
        return "applied", (str(row["restaurant_id"]) if newly_past_due else None)
