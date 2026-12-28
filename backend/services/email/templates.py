"""Build a ready-to-send email (subject, plain text, HTML) in the recipient's language."""

from __future__ import annotations

from dataclasses import dataclass

from core.locales import FALLBACK_LOCALE, LOCALES, is_supported_locale
from services.email.copy import COMMON, TEMPLATES
from services.email.layout import render_html

LOGO_PATH = "/email/tafrito-logo.png"  # served from frontend/public/email


@dataclass(frozen=True)
class Email:
    subject: str
    text: str
    html: str


def resolve_locale(*candidates: object) -> str:
    """First supported code among the candidates (owner profile, restaurant default, ...), else English."""
    for value in candidates:
        if is_supported_locale(value):
            return str(value).strip().lower()
    return FALLBACK_LOCALE


def build_email(
    kind: str,
    locale: str,
    *,
    name: str,
    site: str,
    cta_url: str | None = None,
    link_url: str | None = None,
) -> Email:
    """Render template `kind` for `locale`.

    `name` fills {name}: the restaurant, or the guest's first name for `welcome_lead`.
    `cta_url` adds the main button: "open dashboard" for the owner welcome, "visit Tafrito" for the lead
    welcome, "choose a plan" / "update payment" for the billing emails, "reply to us" (a mailto) for the rest. `link_url` adds the live-menu link.
    """
    loc = resolve_locale(locale)
    copy = TEMPLATES[kind]
    subject, heading, body = copy.get(loc) or copy[FALLBACK_LOCALE]
    common = COMMON.get(loc) or COMMON[FALLBACK_LOCALE]
    site = site.rstrip("/")

    subject, heading, body = (s.replace("{name}", name) for s in (subject, heading, body))
    greeting = common["hello"].replace("{name}", name) if kind == "welcome_lead" else None

    cta_label = {
        "welcome_owner": "open",
        "welcome_lead": "visit",
        "trial_d23": "plan",
        "trial_d28": "plan",
        "trial_ended": "plan",
        "payment_failed": "pay",
        "staff_invite": "staff",
    }.get(kind, "cta_reply")
    cta = (common[cta_label], cta_url) if cta_url else None
    link = (common["live"], link_url) if link_url else None

    html = render_html(
        locale=loc,
        rtl=LOCALES[loc],
        title=subject,
        heading=heading,
        body=body,
        greeting=greeting,
        cta=cta,
        link=link,
        footer=common["reply"],
        signoff=common["signoff"],
        logo_url=site + LOGO_PATH,
        site_url=site,
    )
    parts = [heading, ""]
    if greeting:
        parts += [greeting, ""]
    parts += [body, ""]
    if cta:
        parts += [f"{cta[0]}: {cta[1]}"]
    if link:
        parts += [f"{link[0]}: {link[1]}"]
    parts += ["", common["signoff"], "", common["reply"], site]
    return Email(subject=subject, text="\n".join(parts), html=html)
