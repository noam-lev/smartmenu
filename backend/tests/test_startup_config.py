from core.config import Settings
import pytest


def test_production_fails_fast_without_required_env(monkeypatch):
    for name in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "CORS_ORIGINS", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(RuntimeError, match="SUPABASE_URL"):
        Settings().validate_for_startup()


def test_development_skips_validation_and_has_localhost_cors(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    s = Settings()
    s.validate_for_startup()
    assert s.cors_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]
