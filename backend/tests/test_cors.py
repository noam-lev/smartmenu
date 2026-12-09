import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from core.config import Settings, normalize_origins
from main import build_cors_kwargs

PREVIEW = r"^https://tafrito-.*-noam-levs-projects\.vercel\.app$"
PREVIEW_ORIGIN = "https://tafrito-co6126srk-noam-levs-projects.vercel.app"
PROD_ENV = {
    "SUPABASE_URL": "https://x.supabase.co",
    "SUPABASE_SERVICE_KEY": "k",
    "OPENAI_API_KEY": "k",
    "CLOUDINARY_CLOUD_NAME": "c",
    "CLOUDINARY_API_KEY": "k",
    "CLOUDINARY_API_SECRET": "s",
}


def _settings(monkeypatch, env: str = "production", **vars: str) -> Settings:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("CORS_ORIGIN_REGEX", raising=False)
    monkeypatch.setenv("ENVIRONMENT", env)
    for k, v in {**PROD_ENV, **vars}.items():
        monkeypatch.setenv(k, v)
    return Settings()


def _client(settings: Settings) -> TestClient:
    app = FastAPI()
    app.add_middleware(CORSMiddleware, **build_cors_kwargs(settings))

    @app.get("/ping")
    def ping() -> dict[str, bool]:
        return {"ok": True}

    return TestClient(app)


def _preflight(client: TestClient, origin: str):
    return client.options(
        "/ping",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )


def test_normalize_origins_strips_whitespace_quotes_slashes_and_dupes():
    assert normalize_origins([" https://a.app/ ", '"https://b.app"', "", "https://a.app"]) == [
        "https://a.app",
        "https://b.app",
    ]


def test_exact_origin_with_trailing_slash_in_env_matches(monkeypatch):
    s = _settings(monkeypatch, CORS_ORIGINS=" https://tafrito.com/ , https://www.tafrito.com ")
    c = _client(s)
    r = c.get("/ping", headers={"Origin": "https://tafrito.com"})
    assert r.headers["access-control-allow-origin"] == "https://tafrito.com"
    assert r.headers["access-control-allow-credentials"] == "true"


def test_production_default_has_no_regex(monkeypatch):
    s = _settings(monkeypatch, CORS_ORIGINS="https://tafrito.com")
    assert "allow_origin_regex" not in build_cors_kwargs(s)
    r = _client(s).get("/ping", headers={"Origin": PREVIEW_ORIGIN})
    assert "access-control-allow-origin" not in r.headers


def test_regex_allows_preview_origin_get_and_preflight(monkeypatch):
    s = _settings(monkeypatch, CORS_ORIGINS="https://tafrito.com", CORS_ORIGIN_REGEX=PREVIEW)
    s.validate_for_startup()
    c = _client(s)
    r = c.get("/ping", headers={"Origin": PREVIEW_ORIGIN})
    assert r.headers["access-control-allow-origin"] == PREVIEW_ORIGIN
    assert r.headers["access-control-allow-credentials"] == "true"
    p = _preflight(c, PREVIEW_ORIGIN)
    assert p.status_code == 200
    assert p.headers["access-control-allow-origin"] == PREVIEW_ORIGIN
    # exact origins still work alongside the regex
    assert _client(s).get("/ping", headers={"Origin": "https://tafrito.com"}).headers[
        "access-control-allow-origin"
    ] == "https://tafrito.com"


def test_regex_rejects_foreign_origins(monkeypatch):
    s = _settings(monkeypatch, CORS_ORIGINS="https://tafrito.com", CORS_ORIGIN_REGEX=PREVIEW)
    c = _client(s)
    for origin in (
        "https://tafrito-x-other-projects.vercel.app",
        PREVIEW_ORIGIN + ".evil.com",
        "https://evil.com/https://tafrito-a-noam-levs-projects.vercel.app",
    ):
        assert "access-control-allow-origin" not in c.get("/ping", headers={"Origin": origin}).headers
        assert "access-control-allow-origin" not in _preflight(c, origin).headers


def test_regex_is_combined_with_dev_local_regex(monkeypatch):
    s = _settings(monkeypatch, env="development", CORS_ORIGIN_REGEX=PREVIEW)
    c = _client(s)
    for origin in ("http://localhost:5173", "http://10.0.0.5:3000", PREVIEW_ORIGIN):
        assert c.get("/ping", headers={"Origin": origin}).headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("bad", [".*", r"https://.*", r"^https://.*\.com$"])
def test_startup_rejects_permissive_regex(monkeypatch, bad):
    s = _settings(monkeypatch, CORS_ORIGINS="https://tafrito.com", CORS_ORIGIN_REGEX=bad)
    with pytest.raises(RuntimeError, match="too permissive"):
        s.validate_for_startup()


def test_startup_rejects_invalid_regex(monkeypatch):
    s = _settings(monkeypatch, CORS_ORIGINS="https://tafrito.com", CORS_ORIGIN_REGEX="([")
    with pytest.raises(RuntimeError, match="not a valid regex"):
        s.validate_for_startup()


def test_startup_rejects_wildcard_origin(monkeypatch):
    s = _settings(monkeypatch, CORS_ORIGINS="*")
    with pytest.raises(RuntimeError, match=r"must not contain '\*'"):
        s.validate_for_startup()


def test_production_still_requires_cors_origins_even_with_regex(monkeypatch):
    s = _settings(monkeypatch, CORS_ORIGIN_REGEX=PREVIEW)
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        s.validate_for_startup()
