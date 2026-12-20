"""Every email renders in every supported language, RTL where needed, with the logo."""

from __future__ import annotations

import pytest

from core.locales import LOCALES
from services.email import build_email, resolve_locale
from services.email.copy import COMMON, TEMPLATES

SITE = "https://tafrito.com"


def test_every_template_covers_every_language() -> None:
    for kind, by_locale in TEMPLATES.items():
        assert set(by_locale) == set(LOCALES), kind
    assert set(COMMON) == set(LOCALES)
    for loc, strings in COMMON.items():
        assert set(strings) == set(COMMON["en"]), loc


@pytest.mark.parametrize("kind", list(TEMPLATES))
@pytest.mark.parametrize("locale", list(LOCALES))
def test_render(kind: str, locale: str) -> None:
    mail = build_email(kind, locale, name="Café <Rosa>", site=SITE, cta_url=f"{SITE}/x", link_url=f"{SITE}/m")
    assert "{name}" not in mail.subject + mail.text + mail.html
    assert f'dir="{"rtl" if LOCALES[locale] else "ltr"}"' in mail.html
    assert f'lang="{locale}"' in mail.html
    assert f"{SITE}/email/tafrito-logo.png" in mail.html
    assert "Café &lt;Rosa&gt;" in mail.html or kind == "welcome_lead" or "Café" not in mail.html
    assert "<Rosa>" not in mail.html  # escaped
    assert mail.subject and mail.text


def test_locale_fallbacks() -> None:
    assert resolve_locale(None, "xx", "HE") == "he"
    assert resolve_locale("zz", None) == "en"
    assert "תודה" in build_email("welcome_lead", "he", name="דנה", site=SITE).text
    assert build_email("welcome_lead", "zz", name="Dana", site=SITE).subject == "Welcome to Tafrito"
