import logging
from functools import lru_cache
from typing import TypedDict

import httpx

from fastapi import Depends, Header, HTTPException, Request, status
from supabase import Client, ClientOptions, create_client

from core.config import get_settings
from core.features import (
    DEFAULT_PLAN_TIER,
    DEFAULT_SUBSCRIPTION_STATUS,
    plan_meets_feature,
)
from core.mfa import has_verified_factor, mfa_satisfied, token_aal
from db.repository import MenuRepository
from db.stores.accounts import AccountStore
from db.stores.menus import MenuStore
from db.stores.base import Store
from db.supabase_dal import SupabaseDAL
from services import analytics

logger = logging.getLogger(__name__)


class RestaurantAccessContext(TypedDict):
    restaurant_id: str
    restaurant_slug: str
    user_id: str
    role: str | None
    plan_tier: str
    subscription_status: str


@lru_cache
def get_supabase_client() -> Client:
    settings = get_settings()

    if not settings.is_supabase_configured:
        raise RuntimeError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_KEY."
        )

    # One client serves every request from several threads. The library's default is
    # HTTP/2, where those threads share a single connection and requests fail at random
    # with "ReadError: Resource temporarily unavailable". HTTP/1.1 gives each its own.
    return create_client(
        settings.supabase_url,
        settings.supabase_service_key,
        options=ClientOptions(httpx_client=httpx.Client(http2=False, timeout=120, follow_redirects=True)),
    )


def get_db() -> MenuRepository:
    return SupabaseDAL(client=get_supabase_client())


def get_menus(supabase_client: Client = Depends(get_supabase_client)) -> MenuStore:
    return MenuStore(supabase_client)


def get_accounts(supabase_client: Client = Depends(get_supabase_client)) -> AccountStore:
    return AccountStore(supabase_client)


async def _fetch_active_subscription(
    accounts: AccountStore,
    restaurant_id: str,
) -> tuple[str, str]:
    """Return (plan_tier, subscription_status) for the restaurant's active subscription."""
    row = await accounts.active_subscription(restaurant_id)
    if not row:
        return DEFAULT_PLAN_TIER, DEFAULT_SUBSCRIPTION_STATUS

    plan_tier = str(row.get("plan_tier") or DEFAULT_PLAN_TIER).strip().lower()
    subscription_status = str(row.get("status") or DEFAULT_SUBSCRIPTION_STATUS).strip().lower()
    return plan_tier, subscription_status


def _build_access_context(
    *,
    restaurant_id: str,
    restaurant_slug: str,
    user_id: str,
    role: str | None,
    plan_tier: str,
    subscription_status: str,
) -> RestaurantAccessContext:
    return RestaurantAccessContext(
        restaurant_id=restaurant_id,
        restaurant_slug=restaurant_slug,
        user_id=user_id,
        role=role,
        plan_tier=plan_tier,
        subscription_status=subscription_status,
    )


async def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    supabase_client: Client = Depends(get_supabase_client),
) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        # Network call to Supabase Auth: run off the event loop (and time it).
        auth_response = await Store._run(supabase_client.auth.get_user, token.strip())
    except Exception as exc:
        logger.warning("Rejected request with invalid bearer token: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = getattr(auth_response, "user", None)
    user_id = str(getattr(user, "id", "") or "")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication session.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    request.state.user_id = user_id  # read when a refusal is reported (main.py)
    request.state.mfa_enrolled = has_verified_factor(user)
    request.state.aal = token_aal(token.strip())
    return user_id


def _superadmin_session_ok(request: Request) -> bool:
    return mfa_satisfied(
        enrolled=getattr(request.state, "mfa_enrolled", False), aal=getattr(request.state, "aal", "")
    )


_READ_ONLY_STATUSES = frozenset({"grace", "expired"})
STAFF_ROLE = "staff"


async def verify_restaurant_access(
    restaurant_slug: str,
    request: Request,
    user_id: str = Depends(get_current_user),
    accounts: AccountStore = Depends(get_accounts),
) -> RestaurantAccessContext:
    return await _verify_access(restaurant_slug, request, user_id, accounts, allow_locked=False)


async def verify_staff_access(
    restaurant_slug: str,
    request: Request,
    user_id: str = Depends(get_current_user),
    accounts: AccountStore = Depends(get_accounts),
) -> RestaurantAccessContext:
    """Owners, the superadmin and waiters: the orders screen and staff orders only."""
    return await _verify_access(
        restaurant_slug, request, user_id, accounts, allow_locked=False, allow_staff=True
    )


async def verify_billing_access(
    restaurant_slug: str,
    request: Request,
    user_id: str = Depends(get_current_user),
    accounts: AccountStore = Depends(get_accounts),
) -> RestaurantAccessContext:
    """Like verify_restaurant_access, but still allowed once the trial ended (that is when owners pay)."""
    return await _verify_access(restaurant_slug, request, user_id, accounts, allow_locked=True)


async def _verify_access(
    restaurant_slug: str,
    request: Request,
    user_id: str,
    accounts: AccountStore,
    *,
    allow_locked: bool,
    allow_staff: bool = False,
) -> RestaurantAccessContext:
    restaurant_id = await accounts.restaurant_id_by_slug(restaurant_slug)
    if not restaurant_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )

    plan_tier, subscription_status = await _fetch_active_subscription(accounts, restaurant_id)

    # Without the second step the superadmin is treated like anyone else: own restaurants only.
    if await accounts.profile_role(user_id) == "superadmin" and _superadmin_session_ok(request):
        return _build_access_context(
            restaurant_id=restaurant_id,
            restaurant_slug=restaurant_slug,
            user_id=user_id,
            role="superadmin",
            plan_tier=plan_tier,
            subscription_status=subscription_status,
        )

    membership = await accounts.membership(restaurant_id, user_id)
    if not membership:
        logger.warning(
            "Access denied: user %s is not a member of restaurant slug=%s id=%s",
            user_id,
            restaurant_slug,
            restaurant_id,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this restaurant.",
        )

    # A waiter is a member too, but must never reach the owner's routes.
    if membership.get("role") == STAFF_ROLE and not allow_staff:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the restaurant owner can do this.",
        )

    sub_status, sub_tier = (
        await accounts.subscription_status(restaurant_id)
        if request.method not in ("GET", "HEAD", "OPTIONS") and not allow_locked
        else ("", "")
    )
    # Only unpaid (free-plan) restaurants whose trial ended are locked; any paid plan never is.
    if sub_status in _READ_ONLY_STATUSES and sub_tier == DEFAULT_PLAN_TIER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "reason": "read_only_grace",
                "message": "The trial has ended: this restaurant is read-only. Contact us to continue.",
            },
        )

    return _build_access_context(
        restaurant_id=restaurant_id,
        restaurant_slug=restaurant_slug,
        user_id=user_id,
        role=membership.get("role"),
        plan_tier=plan_tier,
        subscription_status=subscription_status,
    )


async def verify_superadmin(
    request: Request,
    user_id: str = Depends(get_current_user),
    accounts: AccountStore = Depends(get_accounts),
) -> str:
    """Verify the current user has superadmin role. Returns user_id."""
    if await accounts.profile_role(user_id) != "superadmin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superadmin access required.",
        )
    if not _superadmin_session_ok(request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "mfa_required", "message": "Complete the authenticator step to continue."},
        )
    return user_id


class FeatureAccessChecker:
    """FastAPI dependency: Depends(verify_feature_access(\"feature_name\"))."""

    def __init__(self, feature_name: str) -> None:
        self.feature_name = feature_name

    async def __call__(
        self,
        access: RestaurantAccessContext = Depends(verify_restaurant_access),
    ) -> RestaurantAccessContext:
        role = str(access.get("role") or "").strip().lower()
        if role == "superadmin":
            return access

        plan_tier = str(access.get("plan_tier") or DEFAULT_PLAN_TIER)
        try:
            allowed = plan_meets_feature(plan_tier, self.feature_name)
        except KeyError:
            logger.error("Misconfigured feature flag: %s", self.feature_name)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Feature configuration error.",
            ) from None

        if not allowed:
            analytics.capture(access["user_id"], "limit_hit", {"limit": "forbidden_plan", "feature": self.feature_name})
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Upgrade your plan to access: {self.feature_name}",
            )

        return access


def verify_feature_access(feature_name: str) -> FeatureAccessChecker:
    return FeatureAccessChecker(feature_name)
