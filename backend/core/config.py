import logging
import os
from functools import lru_cache

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

load_dotenv()


_DEV_CORS_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]


def _parse_cors_origins() -> list[str]:
    configured = os.getenv("CORS_ORIGINS", "")
    if configured.strip():
        return [origin.strip() for origin in configured.split(",") if origin.strip()]
    return []


class Settings:
    def __init__(self) -> None:
        self.app_name = os.getenv("APP_NAME", "SmartMenu API")
        self.environment = os.getenv("ENVIRONMENT", "production").strip().lower()
        self.supabase_url = os.getenv("SUPABASE_URL", "")
        self.supabase_service_key = os.getenv("SUPABASE_SERVICE_KEY", "")
        self.cors_origins = _parse_cors_origins()
        if not self.cors_origins and self.environment == "development":
            self.cors_origins = list(_DEV_CORS_ORIGINS)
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
        if not self.resend_api_key:
            logger.warning("RESEND_API_KEY is not set: lead capture will return 503.")

    @property
    def is_supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
