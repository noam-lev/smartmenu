from __future__ import annotations

import re
from pathlib import Path

import pytest

from services import image_service as svc


def test_default_prod(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    assert svc.folder_root() == "smartmenu-prod"
    assert svc.restaurant_folder("Yossis") == "smartmenu-prod/yossis"
    assert svc.onboarding_folder() == "smartmenu-prod/onboarding"
    assert svc.draft_folder("d1") == "smartmenu-prod/drafts/d1"


@pytest.mark.parametrize("value", ["development", "dev", " DEV ", "Development"])
def test_development_aliases(monkeypatch, value):
    monkeypatch.setenv("ENVIRONMENT", value)
    assert svc.folder_root() == "smartmenu-dev"


def test_dev_alias_is_not_production(monkeypatch):
    from core.config import Settings

    monkeypatch.setenv("ENVIRONMENT", "dev")
    assert not Settings().is_production


def test_scope_allows_current_and_legacy_only(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    base = "https://res.cloudinary.com/x/image/upload/v1/"
    assert svc.url_in_restaurant_scope(base + "smartmenu-prod/alpha/a.jpg", "alpha")
    assert svc.url_in_restaurant_scope(base + "smartmenu/alpha/a.jpg", "alpha")
    assert not svc.url_in_restaurant_scope(base + "smartmenu-dev/alpha/a.jpg", "alpha")
    assert not svc.url_in_restaurant_scope(base + "smartmenu-prod/bravo/a.jpg", "alpha")
    assert not svc.url_in_restaurant_scope(base + "xsmartmenu/alpha/a.jpg", "alpha")


def test_scope_checks_the_image_that_would_be_deleted(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    base = "https://res.cloudinary.com/x/image/upload/v1/"
    mine = "/smartmenu-prod/alpha/"
    victim = base + "smartmenu-prod/bravo/a.jpg"
    for url in (
        victim + "?x=" + mine,
        victim + "#" + mine,
        base + "smartmenu-prod/bravo" + mine + "a.jpg",
        "https://evil.example/x/image/upload/v1" + mine + "a.jpg",
        "https://res.cloudinary.com" + mine + "a.jpg",
    ):
        assert not svc.url_in_restaurant_scope(url, "alpha"), url


@pytest.mark.parametrize("slug", ["drafts", "onboarding", "Drafts"])
def test_shared_folders_are_never_a_restaurants_scope(monkeypatch, slug):
    monkeypatch.setenv("ENVIRONMENT", "production")
    url = f"https://res.cloudinary.com/x/image/upload/v1/smartmenu-prod/{slug.lower()}/d1/a.jpg"
    assert not svc.url_in_restaurant_scope(url, slug)


def test_no_route_hardcodes_the_legacy_folder():
    routes = Path(__file__).resolve().parents[1] / "api" / "routes"
    offenders = [p.name for p in routes.rglob("*.py") if re.search(r"""["']smartmenu/""", p.read_text())]
    assert offenders == []
