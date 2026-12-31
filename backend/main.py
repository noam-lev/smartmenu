import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from api.routes import diner, diner_events, floor, internal, marketing, onboarding, ordering_settings, orders, printing, owner, owner_billing, owner_menus, owner_stats, service_calls, superadmin, superadmin_coupons, superadmin_flags, superadmin_plan_limits, superadmin_restaurants, superadmin_stats, staff, webhooks
from core.body_limit import BodyLimitMiddleware
from core.config import Settings, get_settings
from core.exceptions import CustomHTTPException
from core.timing import TimingMiddleware
from services import analytics

logger = logging.getLogger(__name__)

settings = get_settings()
settings.validate_for_startup()

UVICORN_LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "default": {
            "fmt": "%(asctime)s | %(levelprefix)s | %(name)s | %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S",
            "use_colors": None,
        },
        "access": {
            "fmt": "%(asctime)s | %(levelprefix)s | %(client_addr)s - \"%(request_line)s\" %(status_code)s",
            "datefmt": "%Y-%m-%d %H:%M:%S",
            "use_colors": None,
        },
    },
    "handlers": {
        "default": {
            "formatter": "default",
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stderr",
        },
        "access": {
            "formatter": "access",
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
        },
    },
    "loggers": {
        "uvicorn": {"handlers": ["default"], "level": "INFO", "propagate": False},
        "uvicorn.error": {"level": "INFO"},
        "uvicorn.access": {"handlers": ["access"], "level": "INFO", "propagate": False},
    },
}

# The interactive API docs are a development tool; in production they only map the API for strangers.
_DOCS = {} if not settings.is_production else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title=settings.app_name, **_DOCS)

_DEV_LOCAL_ORIGIN_REGEX = (
    r"https?://(localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3})(:\d+)?"
)


def build_cors_kwargs(config: Settings) -> dict[str, object]:
    """CORS options. Exact origins always; regex only when explicitly configured
    (or the localhost/LAN regex in development). Never a wildcard."""
    regexes: list[str] = []
    if config.environment == "development":
        # LAN IPs change often during local dev; allowed only in development.
        regexes.append(_DEV_LOCAL_ORIGIN_REGEX)
    if config.cors_origin_regex:
        regexes.append(config.cors_origin_regex)
    kwargs: dict[str, object] = {
        "allow_credentials": True,
        "allow_methods": ["*"],
        "allow_headers": ["*"],
        "allow_origins": config.cors_origins,
    }
    if regexes:
        kwargs["allow_origin_regex"] = "|".join(f"(?:{r})" for r in regexes)
    return kwargs


# Added before CORS so that its 413 answers still carry the CORS headers.
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(CORSMiddleware, **build_cors_kwargs(settings))
# Added last = outermost, so the timing covers CORS handling too.
app.add_middleware(TimingMiddleware)


@app.exception_handler(CustomHTTPException)
async def custom_http_exception_handler(
    _request: Request,
    exc: CustomHTTPException,
) -> JSONResponse:
    content: dict[str, str] = {"detail": exc.message}
    code = getattr(exc, "code", None)
    if isinstance(code, str) and code:
        content["code"] = code
    return JSONResponse(
        status_code=exc.status_code,
        content=content,
    )


@app.exception_handler(HTTPException)
async def limit_reporting_exception_handler(request: Request, exc: HTTPException) -> Response:
    """Counts the times a signed-in user ran into a plan limit, then answers as usual."""
    detail = exc.detail if isinstance(exc.detail, dict) else {}
    code = detail.get("reason") or detail.get("code")
    user_id = getattr(request.state, "user_id", None)
    if user_id and code in analytics.PLAN_LIMIT_CODES:
        analytics.capture(user_id, "limit_hit", {"limit": code})
    return await http_exception_handler(request, exc)


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    return {"status": "ok", "environment": settings.environment}


app.include_router(diner.router, prefix="/api/diner")
app.include_router(diner_events.router, prefix="/api/diner")
app.include_router(orders.diner_router, prefix="/api/diner")
app.include_router(orders.owner_router, prefix="/api/owner")
app.include_router(ordering_settings.owner_router, prefix="/api/owner")
app.include_router(owner_stats.router, prefix="/api/owner")
app.include_router(staff.router, prefix="/api/owner")
app.include_router(printing.owner_router, prefix="/api/owner")
app.include_router(printing.printer_router, prefix="/api/print")
app.include_router(floor.router, prefix="/api/owner")
app.include_router(service_calls.owner_router, prefix="/api/owner")
app.include_router(service_calls.diner_router, prefix="/api/diner")
app.include_router(internal.router, prefix="/api/internal")
app.include_router(marketing.router, prefix="/api/marketing")
app.include_router(onboarding.router, prefix="/api/onboarding")
app.include_router(owner.router, prefix="/api/owner")
app.include_router(owner_menus.router, prefix="/api/owner")
app.include_router(owner_billing.router, prefix="/api/owner")
app.include_router(superadmin.router, prefix="/api/superadmin")
app.include_router(superadmin_restaurants.router, prefix="/api/superadmin")
app.include_router(superadmin_plan_limits.router, prefix="/api/superadmin")
app.include_router(superadmin_flags.router, prefix="/api/superadmin")
app.include_router(superadmin_coupons.router, prefix="/api/superadmin")
app.include_router(superadmin_stats.router, prefix="/api/superadmin")
app.include_router(ordering_settings.superadmin_router, prefix="/api/superadmin")
app.include_router(webhooks.router, prefix="/api/webhooks")


def main() -> None:
    import os

    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        reload=not settings.is_production,
        log_config=UVICORN_LOG_CONFIG,
    )


if __name__ == "__main__":
    main()
