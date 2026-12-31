"""Email-safe HTML shell: table layout, inline styles, hosted logo, RTL for he/ar.

No web fonts and no CSS classes (many clients strip <style>), so everything is inline.
"""

from __future__ import annotations

from html import escape

CREAM = "#F5F2EB"
CARD = "#FFFDF8"
ESPRESSO = "#3E2723"
MUTED = "#5D4037"
BORDER = "#D7CCC8"
GREEN = "#2E7D32"
ORANGE = "#F57F17"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,'Noto Sans Hebrew','Noto Sans Arabic','Noto Sans JP','Noto Sans KR','Noto Sans SC','Noto Sans Devanagari',sans-serif"


def _paragraphs(text: str) -> str:
    return "".join(
        f'<p style="margin:0 0 16px;font-size:16px;line-height:1.6;color:{ESPRESSO};">'
        f"{escape(p).replace(chr(10), '<br>')}</p>"
        for p in text.split("\n\n")
        if p.strip()
    )


def render_html(
    *,
    locale: str,
    rtl: bool,
    title: str,
    heading: str,
    body: str,
    greeting: str | None,
    cta: tuple[str, str] | None,
    link: tuple[str, str] | None,
    contact: tuple[str, str],
    signoff: str,
    logo_url: str,
    site_url: str,
) -> str:
    d, align = ("rtl", "right") if rtl else ("ltr", "left")
    button = ""
    if cta:
        label, url = cta
        button = (
            '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:8px 0 20px;"><tr>'
            f'<td style="background:{GREEN};border-radius:999px;">'
            f'<a href="{escape(url, quote=True)}" style="display:inline-block;padding:13px 28px;font-size:16px;'
            f'font-weight:700;color:#FFFFFF;text-decoration:none;font-family:{FONT};">{escape(label)}</a>'
            "</td></tr></table>"
        )
    secondary = ""
    if link:
        label, url = link
        secondary = (
            f'<p style="margin:0 0 16px;font-size:15px;"><a href="{escape(url, quote=True)}" '
            f'style="color:{GREEN};font-weight:600;text-decoration:underline;">{escape(label)}</a></p>'
        )
    hello = (
        f'<p style="margin:0 0 16px;font-size:16px;line-height:1.6;color:{ESPRESSO};">{escape(greeting)}</p>'
        if greeting
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="{escape(locale)}" dir="{d}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light">
<title>{escape(title)}</title>
</head>
<body style="margin:0;padding:0;background:{CREAM};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{CREAM};">
<tr><td align="center" style="padding:28px 12px;">
<table role="presentation" width="560" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:560px;font-family:{FONT};">
<tr><td align="center" style="padding:0 0 18px;">
<a href="{escape(site_url, quote=True)}"><img src="{escape(logo_url, quote=True)}" width="220" alt="Tafrito" style="display:block;border:0;width:220px;max-width:100%;height:auto;"></a>
</td></tr>
<tr><td style="background:{CARD};border:1px solid {BORDER};border-top:4px solid {ORANGE};border-radius:6px;padding:30px 32px;text-align:{align};" dir="{d}">
<h1 style="margin:0 0 18px;font-size:23px;line-height:1.3;font-weight:700;color:{ESPRESSO};">{escape(heading)}</h1>
{hello}{_paragraphs(body)}{button}{secondary}
<p style="margin:24px 0 0;font-size:15px;line-height:1.6;color:{MUTED};">{escape(signoff).replace(chr(10), "<br>")}</p>
</td></tr>
<tr><td align="center" style="padding:18px 8px 0;font-size:13px;line-height:1.5;color:{MUTED};" dir="{d}">
<a href="{escape(contact[1], quote=True)}" style="display:inline-block;margin:0 0 12px;padding:8px 20px;border:1px solid {GREEN};border-radius:999px;color:{GREEN};font-weight:600;text-decoration:none;">{escape(contact[0])}</a><br>
<a href="{escape(site_url, quote=True)}" style="color:{MUTED};text-decoration:underline;">tafrito.com</a>
</td></tr>
</table>
</td></tr></table>
</body>
</html>"""
