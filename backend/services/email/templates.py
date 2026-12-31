"""Build a ready-to-send email (subject, plain text, HTML) in the recipient's language."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from core.locales import FALLBACK_LOCALE, LOCALES, is_supported_locale
from services.email.copy import COMMON, TEMPLATES
from services.email.copy_card_trial import PLAN_NAMES, PLAN_NAMES_HE
from services.email.layout import render_html

CONTACT_EMAIL = "team@tafrito.com"
LOGO_PATH = "/email/tafrito-logo.png"  # served from frontend/public/email
_MONTHS_EN = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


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


def format_date(value: datetime, locale: str) -> str:
    """A date an owner can't misread: month name in English, the local numeric order elsewhere."""
    y, m, d = value.year, value.month, value.day
    if locale == "en":
        return f"{d} {_MONTHS_EN[m - 1]} {y}"
    if locale in ("zh", "ja"):
        return f"{y}年{m}月{d}日"
    if locale == "ko":
        return f"{y}년 {m}월 {d}일"
    if locale in ("he", "ru", "de", "tr", "uk"):
        return f"{d:02d}.{m:02d}.{y}"
    return f"{d:02d}/{m:02d}/{y}"


def build_email(
    kind: str,
    locale: str,
    *,
    name: str,
    site: str,
    cta_url: str | None = None,
    link_url: str | None = None,
    date: datetime | None = None,
    plan: str | None = None,
    amount: str | None = None,
) -> Email:
    """Render template `kind` for `locale`.

    `name` fills {name}: the restaurant, or the guest's first name for `welcome_lead`.
    `cta_url` adds the main button: "open dashboard" for the owner welcome, "visit Tafrito" for the lead
    welcome, "choose a plan" / "update payment" / "manage subscription" for the billing emails, "reply to us" (a mailto) for the rest. `link_url` adds the live-menu link.
    """
    loc = resolve_locale(locale)
    copy = TEMPLATES[kind]
    subject, heading, body = copy.get(loc) or copy[FALLBACK_LOCALE]
    common = COMMON.get(loc) or COMMON[FALLBACK_LOCALE]
    site = site.rstrip("/")

    day = format_date(date, loc) if date else ""
    names = PLAN_NAMES_HE if loc == "he" else PLAN_NAMES
    values = {"{date}": day, "{plan}": names.get(plan or "", plan or ""), "{amount}": amount or "", "{name}": name}

    def fill(text: str) -> str:
        for key, value in values.items():
            text = text.replace(key, value)
        return text

    subject, heading, body = (fill(s) for s in (subject, heading, body))
    greeting = common["hello"].replace("{name}", name) if kind == "welcome_lead" else None

    cta_label = {
        "welcome_owner": "open",
        "welcome_lead": "visit",
        "trial_d23": "plan",
        "trial_d28": "plan",
        "trial_ended": "plan",
        "payment_failed": "pay",
        "subscription_active": "manage",
        "card_welcome": "manage",
        "card_reminder": "manage",
        "subscription_canceling": "manage",
        "subscription_ended": "plan",
        "subscription_ended_unpaid": "plan",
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
        contact=(common["contact"], f"mailto:{CONTACT_EMAIL}"),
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
    parts += ["", common["signoff"], "", f"{common['contact']}: {CONTACT_EMAIL}", site]
    return Email(subject=subject, text="\n".join(parts), html=html)
