"""Printers and their queue."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from db.stores.base import Store

_TARGET_COLUMNS = "id,restaurant_id,kind,name,paper_width,enabled,last_seen_at,created_at"
FRESH_MINUTES = 30  # a printer that was off must not wake up and print old orders
RESEND_SECONDS = 60
MAX_ATTEMPTS = 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PrintStore(Store):
    def _targets(self) -> Any:
        return self._client.table("print_targets")

    def _jobs(self) -> Any:
        return self._client.table("print_jobs")

    async def targets(self, restaurant_id: str) -> list[dict[str, Any]]:
        return await self._run(
            lambda: self._targets().select(_TARGET_COLUMNS).eq("restaurant_id", restaurant_id)
            .order("created_at").execute().data or []
        )

    async def add_target(self, row: dict[str, Any]) -> dict[str, Any]:
        return await self._run(lambda: self._targets().insert(row).execute().data[0])

    async def remove_target(self, restaurant_id: str, target_id: str) -> bool:
        return await self._run(
            lambda: bool(self._targets().delete().eq("restaurant_id", restaurant_id).eq("id", target_id).execute().data)
        )

    async def target_by_token(self, token_hash: str) -> dict[str, Any] | None:
        def call() -> dict[str, Any] | None:
            rows = self._targets().select(_TARGET_COLUMNS).eq("token_hash", token_hash).eq("enabled", True).execute().data
            if not rows:
                return None
            self._targets().update({"last_seen_at": _now().isoformat()}).eq("id", rows[0]["id"]).execute()
            return rows[0]

        return await self._run(call)

    async def add_job(self, restaurant_id: str, target_id: str) -> None:
        stamp = _now().isoformat()
        await self._run(
            lambda: self._jobs().insert(
                {"restaurant_id": restaurant_id, "target_id": target_id, "status": "queued",
                 "attempts": 0, "created_at": stamp, "updated_at": stamp}
            ).execute()
        )

    def _open_jobs(self, target_id: str) -> list[dict[str, Any]]:
        since = (_now() - timedelta(minutes=FRESH_MINUTES)).isoformat()
        return (
            self._jobs().select("id,order_id,status,attempts,updated_at").eq("target_id", target_id)
            .in_("status", ["queued", "sent"]).gte("created_at", since)
            .order("created_at").limit(50).execute().data or []
        )

    async def next_job(self, target_id: str) -> dict[str, Any] | None:
        def call() -> dict[str, Any] | None:
            stale = (_now() - timedelta(seconds=RESEND_SECONDS)).isoformat()
            for job in self._open_jobs(target_id):
                if job["status"] == "queued":
                    return job
                # Handed out and never confirmed: try again, a few times.
                if str(job.get("updated_at")) < stale:
                    if int(job.get("attempts") or 0) < MAX_ATTEMPTS:
                        return job
                    self._jobs().update({"status": "failed"}).eq("id", job["id"]).execute()
            return None

        return await self._run(call)

    async def oldest_sent(self, target_id: str) -> dict[str, Any] | None:
        return await self._run(
            lambda: next((j for j in self._open_jobs(target_id) if j["status"] == "sent"), None)
        )

    async def get_job(self, target_id: str, job_id: str) -> dict[str, Any] | None:
        return await self._run(
            lambda: next((j for j in self._open_jobs(target_id) if str(j["id"]) == job_id), None)
        )

    async def mark_sent(self, job: dict[str, Any]) -> None:
        await self._run(
            lambda: self._jobs().update(
                {"status": "sent", "attempts": int(job.get("attempts") or 0) + 1, "updated_at": _now().isoformat()}
            ).eq("id", job["id"]).execute()
        )

    async def finish(self, job_id: str, printed: bool) -> None:
        await self._run(
            lambda: self._jobs().update(
                {"status": "done" if printed else "failed", "updated_at": _now().isoformat()}
            ).eq("id", job_id).execute()
        )
