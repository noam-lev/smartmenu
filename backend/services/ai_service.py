from __future__ import annotations

import os

from openai import AsyncOpenAI

from core.locales import LOCALES
from models.schemas import MenuItemTranslationResult, ParsedMenu, SourceMenu

_SYSTEM_PROMPT = (
    "You are an expert data extractor for restaurant menus. "
    "Extract all categories, items, and prices from the image. "
    "Return ONLY schema-compliant JSON.\n\n"
    "CRITICAL STRUCTURE RULES:\n"
    "1) A category is a section header (for example: Starters, Mains, Drinks), not a dish line.\n"
    "2) An item is a dish/beverage line, usually with a price.\n"
    "3) NEVER treat an item line as a category.\n"
    "4) If a line has a price, it should almost always be an item, not a category.\n"
    "5) Categories must contain items. Do not create empty categories.\n"
    "6) Group items under their nearest logical section header.\n\n"
    "SEMANTIC GROUPING RULES:\n"
    "- Use domain judgment to group similar dishes under coherent category names when the menu layout is messy.\n"
    "- Example: cakes, ice cream, and sweet pastries should usually be grouped under a dessert/sweets category.\n"
    "- Example: espresso, cappuccino, latte, tea should usually be grouped under hot drinks.\n"
    "- If multiple nearby lines are clearly item names (and not headers), do NOT create one category per item.\n"
    "- Prefer fewer, meaningful categories over many one-item categories when evidence supports grouping.\n\n"
    "CRITICAL BILINGUAL RULE:\n"
    "- If the menu has both Hebrew and English, map them to their respective `_he` and `_en` fields.\n"
    "- If the menu is ONLY in Hebrew, extract to the `_he` fields, AND act as a professional culinary translator "
    "to automatically generate high-quality translations for the `_en` fields.\n\n"
    "PRICE RULE:\n"
    "- Ensure `base_price` is a clean float with no currency symbol.\n\n"
    "QUALITY RULE:\n"
    "- Do not hallucinate items.\n"
    "- Before finalizing, self-check that category names are section names and not dish names.\n"
    "- Before finalizing, self-check that each category has at least one item and that one-item categories "
    "only exist when the source clearly indicates a true standalone section."
)

_LOCALE_LABELS = {
    "en": "English",
    "he": "Hebrew",
    "ar": "Arabic",
    "ru": "Russian",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "tr": "Turkish",
    "zh": "Chinese (Simplified)",
    "ja": "Japanese",
    "ko": "Korean",
    "hi": "Hindi",
    "uk": "Ukrainian",
}
assert set(_LOCALE_LABELS) == set(LOCALES), "every supported language needs an AI label"

_TRANSLATE_SYSTEM_PROMPT = (
    "You are a High-end Culinary Translator for restaurant menus. "
    "Translate menu item names and descriptions while preserving a premium dining experience.\n\n"
    "NAME RULES:\n"
    "- Keep well-known cultural or regional dish names in their original phonetic form "
    "(for example: Shakshuka, Hummus, Schnitzel, Sabich). "
    "Do NOT replace them with literal descriptive translations (for example, do not translate "
    "Shakshuka to 'Eggs in tomato sauce').\n"
    "- Only translate generic dish names when a natural, elegant equivalent exists in the target language.\n\n"
    "DESCRIPTION RULES:\n"
    "- Translate descriptions to sound appetizing, natural, and native in the target language.\n"
    "- Use elevated but approachable culinary language appropriate for a high-end restaurant menu.\n"
    "- Preserve meaning; do not invent ingredients or claims.\n"
    "- If the source description is empty, return an empty description.\n\n"
    "Return ONLY schema-compliant JSON with `name` and `description`."
)


async def translate_menu_item_fields(
    *,
    name: str,
    description: str,
    target_locale: str,
) -> MenuItemTranslationResult:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    target_label = _LOCALE_LABELS.get(target_locale.strip().lower(), target_locale)
    client = AsyncOpenAI(api_key=api_key)
    completion = await client.beta.chat.completions.parse(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": _TRANSLATE_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Translate the following menu item into {target_label}.\n\n"
                    f"Name: {name.strip()}\n"
                    f"Description: {description.strip() or '(empty)'}"
                ),
            },
        ],
        response_format=MenuItemTranslationResult,
    )

    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise RuntimeError("Failed to parse translation response.")
    return parsed


_SINGLE_IMAGE_USER_TEXT = (
    "Parse this menu image into the requested structured schema. "
    "Important: keep true section headers as categories, and put dish lines under those categories."
)

_MULTI_IMAGE_USER_TEXT = (
    "These are multiple photos/pages of the same restaurant menu. "
    "Combine them into one unified menu in logical reading order. "
    "Do not duplicate categories or items that appear across pages. "
    "Parse into the requested structured schema. "
    "Important: keep true section headers as categories, and put dish lines under those categories."
)


def _image_content_block(data_url: str) -> dict[str, object]:
    return {
        "type": "image_url",
        "image_url": {"url": data_url, "detail": "high"},
    }


_LOCALE_ONLY_NOTE = {
    "he": "Menu language mode: HEBREW ONLY. Fill every name_he / description_he field in Hebrew (translate from the menu's language if it is not Hebrew). Leave every name_en and description_en field as an empty string (null for descriptions).",
    "en": "Menu language mode: ENGLISH ONLY. Fill every name_en / description_en field in English (translate from the menu's language if it is not English). Leave every name_he and description_he field as an empty string (null for descriptions).",
}


async def parse_menu_images(
    image_data_urls: list[str], target_locale: str | None = None
) -> ParsedMenu:
    if not image_data_urls:
        raise ValueError("At least one image is required.")

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    user_text = (
        _MULTI_IMAGE_USER_TEXT
        if len(image_data_urls) > 1
        else _SINGLE_IMAGE_USER_TEXT
    )
    content: list[dict[str, object]] = [
        {"type": "text", "text": user_text},
        *[_image_content_block(url) for url in image_data_urls],
    ]

    client = AsyncOpenAI(api_key=api_key)
    completion = await client.beta.chat.completions.parse(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT + (
                "\n\n" + _LOCALE_ONLY_NOTE[target_locale] if target_locale in _LOCALE_ONLY_NOTE else ""
            )},
            {"role": "user", "content": content},
        ],
        response_format=ParsedMenu,
    )

    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise RuntimeError("Failed to parse AI response into ParsedMenu.")
    return parsed


async def parse_menu_image(base64_image_data: str) -> ParsedMenu:
    return await parse_menu_images([base64_image_data])


_FILL_NOTE = (
    "You will receive a restaurant menu as JSON. In every category and item, one language is filled and the "
    "other is empty. Fill the empty language with a professional culinary translation of the filled one. "
    "Return the SAME structure: same categories, same items, same order, same prices. "
    "Never change, drop, add or reorder anything, and never alter text that is already filled."
)


async def fill_missing_language(menu: ParsedMenu, source_locale: str) -> ParsedMenu:
    """Translate a single-language menu into the other language (Hebrew <-> English)."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured.")
    target = "English" if source_locale == "he" else "Hebrew"
    client = AsyncOpenAI(api_key=api_key)
    completion = await client.beta.chat.completions.parse(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": f"{_FILL_NOTE} Target language: {target}."},
            {"role": "user", "content": menu.model_dump_json()},
        ],
        response_format=ParsedMenu,
    )
    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise RuntimeError("Failed to parse translation response.")
    return parsed


_SOURCE_SYSTEM_PROMPT = (
    _SYSTEM_PROMPT.split("CRITICAL BILINGUAL RULE:")[0]
    + "LANGUAGE RULE:\n"
    "- Return every `name` and `description` in {language}. If the menu is written in another "
    "language, translate it professionally into {language}, keeping well-known dish names in their "
    "original form (for example Shakshuka, Hummus, Schnitzel, Sabich).\n"
    "- Leave `description` empty (null) when the menu gives none.\n\n"
    "PRICE RULE:\n"
    "- Ensure `base_price` is a clean float with no currency symbol.\n\n"
    "QUALITY RULE:\n"
    "- Do not hallucinate items.\n"
    "- Before finalizing, self-check that category names are section names and not dish names."
)


async def parse_menu_source(image_data_urls: list[str], source_locale: str) -> SourceMenu:
    """Scan menu photos into a single-language menu written in `source_locale`."""
    if not image_data_urls:
        raise ValueError("At least one image is required.")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured.")
    label = _LOCALE_LABELS.get(source_locale, "English")
    user_text = _MULTI_IMAGE_USER_TEXT if len(image_data_urls) > 1 else _SINGLE_IMAGE_USER_TEXT
    content: list[dict[str, object]] = [
        {"type": "text", "text": user_text},
        *[_image_content_block(url) for url in image_data_urls],
    ]
    client = AsyncOpenAI(api_key=api_key)
    completion = await client.beta.chat.completions.parse(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": _SOURCE_SYSTEM_PROMPT.replace("{language}", label)},
            {"role": "user", "content": content},
        ],
        response_format=SourceMenu,
    )
    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise RuntimeError("Failed to parse AI response into SourceMenu.")
    return parsed


_TRANSLATE_MENU_NOTE = (
    "You will receive a restaurant menu as JSON written in {source}. Translate every category name, "
    "item name and item description into {target} with a professional culinary translation. "
    "Return the SAME structure: same categories, same items, same order, same prices. "
    "Never change, drop, add or reorder anything. Keep well-known dish names (for example Shakshuka, "
    "Hummus, Schnitzel) in their original form. Leave empty descriptions empty."
)


async def translate_source_menu(menu: SourceMenu, source_locale: str, target_locale: str) -> SourceMenu:
    """Translate a whole single-language menu into another language."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured.")
    note = _TRANSLATE_MENU_NOTE.replace("{source}", _LOCALE_LABELS.get(source_locale, source_locale)).replace(
        "{target}", _LOCALE_LABELS.get(target_locale, target_locale)
    )
    client = AsyncOpenAI(api_key=api_key)
    completion = await client.beta.chat.completions.parse(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": note},
            {"role": "user", "content": menu.model_dump_json()},
        ],
        response_format=SourceMenu,
    )
    parsed = completion.choices[0].message.parsed
    if parsed is None:
        raise RuntimeError("Failed to parse translation response.")
    return parsed
