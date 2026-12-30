"""Superadmin: the business at a glance. Money itself stays in Polar."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from api.dependencies import get_supabase_client, verify_superadmin

router = APIRouter(tags=["superadmin"])


@router.get("/stats")
def get_platform_stats(
    _user_id: str = Depends(verify_superadmin),
    client: Client = Depends(get_supabase_client),
) -> dict[str, Any]:
    try:
        return client.rpc("platform_stats", {}).execute().data or {}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load the statistics. Run the platform_stats migration first.",
        ) from exc
