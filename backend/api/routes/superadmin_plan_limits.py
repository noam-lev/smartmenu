"""Superadmin: read and change the per-plan limits (stored overrides of the code defaults)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from api.dependencies import get_supabase_client, verify_superadmin
from core.features import (
    EDITABLE_LIMITS,
    PLAN_LIMITS,
    TIER_HIERARCHY,
    clean_limit_overrides,
    limit_is_editable,
)
from db.stores.plan_limits import PlanLimitsStore

router = APIRouter(tags=["superadmin"])


def get_plan_limits_store(client: Client = Depends(get_supabase_client)) -> PlanLimitsStore:
    return PlanLimitsStore(client)


def _payload(overrides: dict[str, dict[str, int]]) -> dict[str, Any]:
    tiers = sorted(PLAN_LIMITS, key=lambda t: TIER_HIERARCHY.get(t, 0))
    return {
        "keys": list(EDITABLE_LIMITS),
        "tiers": [
            {
                "tier": t,
                "locked": [k for k in EDITABLE_LIMITS if not limit_is_editable(t, k)],
                "defaults": {k: PLAN_LIMITS[t][k] for k in EDITABLE_LIMITS},
                "values": {k: overrides.get(t, {}).get(k, PLAN_LIMITS[t][k]) for k in EDITABLE_LIMITS},
            }
            for t in tiers
        ],
    }


@router.get("/plan-limits")
async def get_plan_limits(
    _user_id: str = Depends(verify_superadmin),
    store: PlanLimitsStore = Depends(get_plan_limits_store),
) -> dict[str, Any]:
    return _payload(await store.overrides())


@router.put("/plan-limits")
async def put_plan_limits(
    body: dict[str, dict[str, int]],
    _user_id: str = Depends(verify_superadmin),
    store: PlanLimitsStore = Depends(get_plan_limits_store),
) -> dict[str, Any]:
    """Body: {"pro": {"max_items": 1200}, ...} - the full set of overrides (replaces the old one)."""
    cleaned = clean_limit_overrides(body)
    supplied = sum(len(v) for v in body.values())
    if supplied != sum(len(v) for v in cleaned.values()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unknown plan or limit, or a value outside 1-100000.",
        )
    try:
        await store.save_overrides(cleaned)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not save limits. Run the platform_settings migration first.",
        ) from exc
    return _payload(cleaned)
