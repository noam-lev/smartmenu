"""Superadmin: platform-wide on/off switches."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from supabase import Client

from api.dependencies import get_supabase_client, verify_superadmin
from db.stores.platform_flags import PlatformFlagsStore

router = APIRouter(tags=["superadmin"])


class FeatureFlagsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    free_gets_pro_ordering: bool


def get_flags_store(client: Client = Depends(get_supabase_client)) -> PlatformFlagsStore:
    return PlatformFlagsStore(client)


@router.get("/feature-flags")
async def get_feature_flags(
    _user_id: str = Depends(verify_superadmin),
    store: PlatformFlagsStore = Depends(get_flags_store),
) -> dict[str, bool]:
    return await store.flags()


@router.put("/feature-flags")
async def put_feature_flags(
    body: FeatureFlagsBody,
    _user_id: str = Depends(verify_superadmin),
    store: PlatformFlagsStore = Depends(get_flags_store),
) -> dict[str, bool]:
    try:
        await store.save(body.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not save the setting. Run the platform_settings migration first.",
        ) from exc
    return body.model_dump()
