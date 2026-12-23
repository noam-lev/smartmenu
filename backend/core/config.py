import logging
import os
import re
from functools import lru_cache

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

load_dotenv()


_DEV_CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]


def _parse_cors_origins() -> list[str]:
    configured = os.getenv("CORS_ORIGINS", "")
    if configured.strip():
        return normalize_origins(configured.split(","))
    return []


def normalize_origins(raw: list[str]) -> list[str]:
    """Trim whitespace/quotes and trailing slashes; drop empties and duplicates.

    Browsers send ``Origin`` without a trailing slash, so ``https://x.app/``
    in the env var would never match.
    """
    seen: dict[str, None] = {}
    for item in raw:
        origin = item.strip().strip("\"'").strip().rstrip("/")
        if origin:
            seen.setdefault(origin)
    return list(seen)


def _parse_cors_origin_regex() -> str:
    return os.getenv("CORS_ORIGIN_REGEX", "").strip().strip("\"'").strip()


_CORS_REGEX_PROBES = (
    "https://evil.example.com",
    "http://evil.example.com",
    "https://attacker.invalid",
)


def normalize_environment(raw: str | None) -> str:
    """Lowercase ENVIRONMENT; ``dev`` is an alias for ``development``. Unset = production."""
    value = (raw or "production").strip().lower()
    return "development" if value in ("dev", "development") else value


class Settings:
    def __init__(self) -> None:
        self.app_name = os.getenv("APP_NAME", "SmartMenu API")
        self.environment = normalize_environment(os.getenv("ENVIRONMENT"))
        self.supabase_url = os.getenv("SUPABASE_URL", "")
        self.supabase_service_key = os.getenv("SUPABASE_SERVICE_KEY", "")
        self.cors_origins = _parse_cors_origins()
        if not self.cors_origins and self.environment == "development":
            self.cors_origins = list(_DEV_CORS_ORIGINS)
        # Optional: for dynamic origins such as Vercel preview URLs. Matched with
        # re.fullmatch against the Origin header. Leave unset in production.
        self.cors_origin_regex = _parse_cors_origin_regex()
        self.resend_api_key = os.getenv("RESEND_API_KEY", "")
        self.lead_notification_email = os.getenv(
            "LEAD_NOTIFICATION_EMAIL",
            "noam@tafrito.com",
        )
        self.lead_from_email = os.getenv(
            "LEAD_FROM_EMAIL",
            "Tafrito Leads <onboarding@resend.dev>",
        )
        self.lead_reply_to_email = os.getenv("LEAD_REPLY_TO_EMAIL", "")
        self.lead_site_url = os.getenv("LEAD_SITE_URL", "https://tafrito.com")
        # Shared secret for scheduler-called endpoints (/api/internal); unset disables them.
        self.cron_secret = os.getenv("CRON_SECRET", "")
        # Trial-end job (reminders, grace, offline) and the later hard delete. Both OFF until billing
        # exists: the scheduler endpoint is a no-op unless LIFECYCLE_ENABLED, and menus are only
        # deleted permanently when LIFECYCLE_PURGE_ENABLED too.
        self.lifecycle_enabled = os.getenv("LIFECYCLE_ENABLED", "").strip().lower() in ("1", "true", "yes")
        self.lifecycle_purge_enabled = os.getenv("LIFECYCLE_PURGE_ENABLED", "").strip().lower() in ("1", "true", "yes")
        # Polar billing (stage 7). The webhook endpoint answers 404 until POLAR_WEBHOOK_SECRET is set.
        # POLAR_PRODUCT_IDS: {"starter": {"month": "<id>", "year": "<id>"}, "pro": {...}, "enterprise": {...}}
        self.polar_webhook_secret = os.getenv("POLAR_WEBHOOK_SECRET", "")
        self.polar_product_ids = os.getenv("POLAR_PRODUCT_IDS", "")
        # Token for the Polar API; POLAR_SERVER is "sandbox" or "production" (default).
        self.polar_access_token = os.getenv("POLAR_ACCESS_TOKEN", "")
        self.polar_server = os.getenv("POLAR_SERVER", "production").strip().lower()
        # Where Polar sends owners back after paying / leaving the portal (the web app origin).
        self.polar_redirect_app_url = os.getenv("POLAR_REDIRECT_APP_URL", os.getenv("LEAD_SITE_URL", "https://tafrito.com")).rstrip("/")
        # Product analytics. Set in production only; unset = no events are sent.
        self.posthog_key = os.getenv("POSTHOG_KEY", "").strip()
        self.posthog_host = os.getenv("POSTHOG_HOST", "").strip() or "https://eu.i.posthog.com"
        # Sender for signup emails; must be on a domain verified in Resend.
        self.signup_from_email = os.getenv("SIGNUP_FROM_EMAIL", "Tafrito <no-reply@tafrito.com>")

    @property
    def is_production(self) -> bool:
        return self.environment != "development"

    def validate_for_startup(self) -> None:
        """Fail fast (production only) when required env vars are missing."""
        if not self.is_production:
            return
        required = {
            "SUPABASE_URL": self.supabase_url,
            "SUPABASE_SERVICE_KEY": self.supabase_service_key,
            "CORS_ORIGINS": ",".join(self.cors_origins),
            "OPENAI_API_KEY": os.getenv("OPENAI_API_KEY", ""),
            "CLOUDINARY_CLOUD_NAME": os.getenv("CLOUDINARY_CLOUD_NAME", ""),
            "CLOUDINARY_API_KEY": os.getenv("CLOUDINARY_API_KEY", ""),
            "CLOUDINARY_API_SECRET": os.getenv("CLOUDINARY_API_SECRET", ""),
        }
        missing = [name for name, value in required.items() if not value.strip()]
        if missing:
            raise RuntimeError(
                "Missing required environment variables for production: "
                + ", ".join(missing)
                + ". Set them (see backend/.env.example) or set ENVIRONMENT=development."
            )
        self._validate_cors()
        if not self.resend_api_key:
            logger.warning("RESEND_API_KEY is not set: lead capture will return 503.")

    def _validate_cors(self) -> None:
        if "*" in self.cors_origins:
            raise RuntimeError(
                "CORS_ORIGINS must not contain '*': credentials are enabled, so a "
                "wildcard would allow any website to call the API as the user."
            )
        if self.cors_origin_regex:
            try:
                pattern = re.compile(self.cors_origin_regex)
            except re.error as exc:
                raise RuntimeError(f"CORS_ORIGIN_REGEX is not a valid regex: {exc}") from exc
            for probe in _CORS_REGEX_PROBES:
                if pattern.fullmatch(probe):
                    raise RuntimeError(
                        "CORS_ORIGIN_REGEX is too permissive (it matches "
                        f"{probe!r}). Anchor it to your own domain."
                    )
            logger.warning(
                "CORS_ORIGIN_REGEX is set (%s). Intended for dev/preview only.",
                self.cors_origin_regex,
            )

    @property
    def is_supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
