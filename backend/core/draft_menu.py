"""The wizard's draft menu: one source language plus per-language translations.

Stored in onboarding_drafts.parsed_menu as
  {categories: [{name, translations: {loc: {name}}, items: [{name, description, base_price,
   image_url, translations: {loc: {name, description}}}]}], banner_image_url}
Drafts saved before this format used name_he / name_en pairs; `coerce_menu` upgrades them.
"""

from __future__ import annotations

from typing import Any

from core.locales import SUPPORTED_LOCALES


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _is_legacy(raw: dict[str, Any]) -> bool:
    for cat in raw.get("categories") or []:
        if isinstance(cat, dict) and ("name_he" in cat or "name_en" in cat) and "name" not in cat:
            return True
    return False


def _legacy_pair(
    obj: dict[str, Any], source: str, field: str
) -> tuple[str, dict[str, str]]:
    """(source-language text, {other language: text}) from a legacy he/en pair."""
    he, en = _text(obj.get(f"{field}_he")), _text(obj.get(f"{field}_en"))
    by_code = {"he": he, "en": en}
    primary = by_code.get(source) or he or en
    other = "en" if source == "he" else "he"
    extra = by_code[other]
    return primary, ({other: extra} if extra and extra != primary else {})


def coerce_menu(raw: dict[str, Any] | None, source: str) -> dict[str, Any]:
    """The menu in the current format, upgrading a legacy he/en one; unknown languages dropped."""
    raw = raw if isinstance(raw, dict) else {}
    legacy = _is_legacy(raw)
    categories: list[dict[str, Any]] = []
    for cat in raw.get("categories") or []:
        if not isinstance(cat, dict):
            continue
        if legacy:
            name, name_tr = _legacy_pair(cat, source, "name")
            cat_translations = {loc: {"name": t} for loc, t in name_tr.items()}
        else:
            name = _text(cat.get("name"))
            cat_translations = _clean_translations(cat.get("translations"), source, with_description=False)
        items: list[dict[str, Any]] = []
        for item in cat.get("items") or []:
            if not isinstance(item, dict):
                continue
            if legacy:
                iname, iname_tr = _legacy_pair(item, source, "name")
                idesc, idesc_tr = _legacy_pair(item, source, "description")
                translations: dict[str, dict[str, str]] = {}
                for loc in set(iname_tr) | set(idesc_tr):
                    translations[loc] = {"name": iname_tr.get(loc, ""), "description": idesc_tr.get(loc, "")}
            else:
                iname = _text(item.get("name"))
                idesc = _text(item.get("description"))
                translations = _clean_translations(item.get("translations"), source, with_description=True)
            items.append(
                {
                    "name": iname,
                    "description": idesc or None,
                    "base_price": item.get("base_price") or 0,
                    "sizes": [
                        {
                            "name": _text(size.get("name")),
                            "price": size.get("price") or 0,
                            "translations": _clean_translations(size.get("translations"), source, with_description=False),
                        }
                        for size in item.get("sizes") or []
                        if isinstance(size, dict)
                    ],
                    "image_url": item.get("image_url"),
                    "translations": translations,
                    "page": item.get("page"),
                    "flags": item.get("flags") or [],
                }
            )
        categories.append({"name": name, "translations": cat_translations, "items": items})
    return {
        "categories": categories,
        "banner_image_url": raw.get("banner_image_url"),
        "failed_pages": raw.get("failed_pages") or [],
        "unclear_pages": raw.get("unclear_pages") or [],
    }


def _clean_translations(raw: Any, source: str, *, with_description: bool) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    if not isinstance(raw, dict):
        return out
    for loc, fields in raw.items():
        code = str(loc).strip().lower()
        if code not in SUPPORTED_LOCALES or code == source or not isinstance(fields, dict):
            continue
        entry = {"name": _text(fields.get("name"))}
        if with_description:
            entry["description"] = _text(fields.get("description"))
        if entry["name"] or entry.get("description"):
            out[code] = entry
    return out


def used_languages(menu: dict[str, Any], source: str) -> list[str]:
    """The source language first, then every language that has some translated text."""
    found: list[str] = []
    for cat in menu.get("categories") or []:
        groups = [cat.get("translations")] + [i.get("translations") for i in cat.get("items") or []]
        for translations in groups:
            for loc, fields in (translations or {}).items():
                if loc != source and loc not in found and (_text(fields.get("name")) or _text(fields.get("description"))):
                    found.append(loc)
    return [source, *found]


def to_spec_categories(menu: dict[str, Any], source: str) -> list[dict[str, Any]]:
    """Categories for the SQL create functions: generic keys plus the legacy he/en keys, so a
    database that has not been migrated yet still stores the base text and the English text."""

    def base(name: str, translations: dict[str, dict[str, str]]) -> str:
        if name:
            return name
        for loc in ("en", *sorted(translations)):
            candidate = _text((translations.get(loc) or {}).get("name"))
            if candidate:
                return candidate
        return ""

    out: list[dict[str, Any]] = []
    for cat in menu.get("categories") or []:
        cat_tr = cat.get("translations") or {}
        cat_name = base(_text(cat.get("name")), cat_tr)
        items = []
        for item in cat.get("items") or []:
            tr = item.get("translations") or {}
            name = base(_text(item.get("name")), tr)
            desc = _text(item.get("description"))
            en = tr.get("en") or {}
            sizes = [
                {
                    "name": base(_text(size.get("name")), size.get("translations") or {}),
                    "price": size.get("price") or 0,
                    "translations": size.get("translations") or {},
                }
                for size in item.get("sizes") or []
            ]
            price = item.get("base_price") or 0
            if sizes:  # one size is just a price; several are billed by size, "from" the cheapest
                price = min(s["price"] for s in sizes)
            items.append(
                {
                    "name": name,
                    "description": desc,
                    "translations": tr,
                    "base_price": price,
                    "sizes": sizes if len(sizes) > 1 else [],
                    "name_he": name,
                    "name_en": _text(en.get("name")),
                    "description_he": desc,
                    "description_en": _text(en.get("description")),
                }
            )
        out.append(
            {
                "name": cat_name,
                "translations": cat_tr,
                "name_he": cat_name,
                "name_en": _text((cat_tr.get("en") or {}).get("name")),
                "items": items,
            }
        )
    return out


def merge_translation(menu: dict[str, Any], translated: dict[str, Any], target: str) -> bool:
    """Copy only the target-language text from a translated single-language menu onto `menu`
    (same shape required); the owner's other fields and photos stay as they are."""
    mine_cats, theirs_cats = menu.get("categories") or [], translated.get("categories") or []
    if len(mine_cats) != len(theirs_cats):
        return False
    for mine, theirs in zip(mine_cats, theirs_cats, strict=True):
        if len(mine.get("items") or []) != len(theirs.get("items") or []):
            return False
    for mine, theirs in zip(mine_cats, theirs_cats, strict=True):
        name = _text(theirs.get("name"))
        if name:
            mine.setdefault("translations", {})[target] = {"name": name}
        for mi, ti in zip(mine.get("items") or [], theirs.get("items") or [], strict=True):
            size_names = ti.get("sizes") or []
            if len(size_names) == len(mi.get("sizes") or []):
                for size, translated_name in zip(mi.get("sizes") or [], size_names, strict=True):
                    if _text(translated_name):
                        size.setdefault("translations", {})[target] = {"name": _text(translated_name)}
            mi.setdefault("translations", {})[target] = {
                "name": _text(ti.get("name")) or _text((mi.get("translations") or {}).get(target, {}).get("name")),
                "description": _text(ti.get("description")),
            }
    return True
