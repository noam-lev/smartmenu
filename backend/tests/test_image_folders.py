from __future__ import annotations

import pytest

from services import image_service as svc


def test_default_prod(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    assert svc.folder_root() == "smartmenu-prod"
    assert svc.restaurant_folder("Yossis") == "smartmenu-prod/yossis"
    assert svc.onboarding_folder() == "smartmenu-prod/onboarding"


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
