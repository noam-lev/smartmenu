from __future__ import annotations

import pytest

from services import image_service as svc


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("CLOUDINARY_FOLDER_PREFIX", raising=False)


def test_default_prod(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    assert svc.folder_root() == "smartmenu-prod"
    assert svc.restaurant_folder("Yossis") == "smartmenu-prod/yossis"
    assert svc.onboarding_folder() == "smartmenu-prod/onboarding"


def test_development_default(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert svc.folder_root() == "smartmenu-dev"


def test_prefix_override(monkeypatch):
    monkeypatch.setenv("CLOUDINARY_FOLDER_PREFIX", "/staging/")
    assert svc.folder_root() == "smartmenu-staging"


def test_scope_allows_current_and_legacy_only(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    base = "https://res.cloudinary.com/x/image/upload/v1/"
    assert svc.url_in_restaurant_scope(base + "smartmenu-prod/alpha/a.jpg", "alpha")
    assert svc.url_in_restaurant_scope(base + "smartmenu/alpha/a.jpg", "alpha")
    assert not svc.url_in_restaurant_scope(base + "smartmenu-dev/alpha/a.jpg", "alpha")
    assert not svc.url_in_restaurant_scope(base + "smartmenu-prod/bravo/a.jpg", "alpha")
    assert not svc.url_in_restaurant_scope(base + "xsmartmenu/alpha/a.jpg", "alpha")
