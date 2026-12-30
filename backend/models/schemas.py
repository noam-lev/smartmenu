from typing import Any

from core.locales import SUPPORTED_LOCALES
from pydantic import BaseModel, Field, field_validator, model_validator


class RestaurantResponse(BaseModel):
    name: str
    slug: str
    theme_color: str
    currency: str
    banner_url: str | None = None
    banner_image_url: str | None = None
    default_locale: str | None = None
    translations: dict[str, Any] | None = None
    settings: dict[str, Any] | None = None


class VariantResponse(BaseModel):
    id: str
    name: str
    price: float
    translations: dict[str, Any] | None = None


MAX_ITEM_SIZES = 12


class SizePayload(BaseModel):
    """One size of a dish as the owner edits it; `id` is set for a size that already exists."""

    id: str | None = Field(default=None, max_length=64)
    name: str = Field(..., min_length=1, max_length=100)
    price: float = Field(..., ge=0)
    translations: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


def check_sizes(sizes: list[SizePayload] | None) -> list[SizePayload] | None:
    """An empty list (single price) or at least two sizes with different names."""
    if not sizes:
        return sizes
    if len(sizes) < 2 or len(sizes) > MAX_ITEM_SIZES:
        raise ValueError(f"A dish with sizes needs 2 to {MAX_ITEM_SIZES} of them.")
    if len({s.name.casefold() for s in sizes}) != len(sizes):
        raise ValueError("Each size needs a different name.")
    return sizes


class OfferItemSnapshotResponse(BaseModel):
    id: str
    name: str
    image_url: str | None = None
    price: float
    translations: dict[str, Any] | None = None


class UpsellRuleResponse(BaseModel):
    id: str
    offer_item_snapshot: OfferItemSnapshotResponse
    custom_message: str
    discount_price: float | None = None
    translations: dict[str, Any] | None = None
    # Server-side only: the offered dish is hidden, so the offer must not be shown.
    offer_hidden: bool = Field(default=False, exclude=True)


class ModifierOptionResponse(BaseModel):
    id: str
    name: str
    price_delta: float = 0
    is_default: bool = False
    is_available: bool = True
    sort_order: int = 0
    translations: dict[str, Any] | None = None


class ModifierGroupResponse(BaseModel):
    id: str
    name: str
    selection_mode: str = "single"
    min_select: int = 0
    max_select: int = 1
    sort_order: int = 0
    options: list[ModifierOptionResponse] = Field(default_factory=list)
    translations: dict[str, Any] | None = None


class ModifierGroupLibraryResponse(ModifierGroupResponse):
    attached_item_count: int = 0


class MenuItemResponse(BaseModel):
    id: str
    name: str
    description: str
    base_price: float
    is_available: bool
    # False = hidden dish: owners and waiters only, never sent to diners.
    is_visible: bool = True
    sort_order: int = 0
    image_url: str | None = None
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] | None = None
    translations: dict[str, Any] | None = None
    variants: list[VariantResponse] = Field(default_factory=list)
    modifier_groups: list[ModifierGroupResponse] = Field(default_factory=list)
    upsell_rules: list[UpsellRuleResponse] = Field(default_factory=list)


class ItemReorderItem(BaseModel):
    item_id: str
    sort_order: int = Field(..., ge=0)


class ItemReorderRequest(BaseModel):
    items: list[ItemReorderItem] = Field(..., min_length=1)


class CategoryResponse(BaseModel):
    id: str
    name: str
    sort_order: int
    header_color: str | None = None
    translations: dict[str, Any] | None = None
    items: list[MenuItemResponse] = Field(default_factory=list)


class MenuResponse(BaseModel):
    id: str
    name: str
    slug: str = "main-menu"
    last_updated: str
    translations: dict[str, Any] | None = None
    categories: list[CategoryResponse] = Field(default_factory=list)


class MenuSummary(BaseModel):
    """A menu as a switcher chip: enough to render a name and link to it."""

    id: str
    slug: str
    name: str
    kind: str = "rotation"
    translations: dict[str, Any] | None = None


class OrderingInfo(BaseModel):
    """What diners may do right now; absent on owner reads."""

    channels: list[str] = Field(default_factory=list)  # "table" | "general" | "named"
    waiter_call: bool = False


class MenuPayload(BaseModel):
    restaurant: RestaurantResponse
    menu: MenuResponse
    # Diner reads only (computed per request, never cached with the menu):
    # parallel menus on offer right now, the menu the QR code opens right now, and
    # whether `menu` is being served at this moment (False = opened by direct link
    # outside its hours).
    parallel_menus: list[MenuSummary] = Field(default_factory=list)
    scheduled_menu_slug: str | None = None
    # What the QR code opens right now (the chip that stands for the main menu).
    scheduled_menu: MenuSummary | None = None
    served_now: bool = True
    ordering: OrderingInfo | None = None


class CategoryCreateRequest(BaseModel):
    """Create a category on the restaurant's active menu."""

    name: str
    locale: str = Field(..., min_length=2, max_length=2)
    header_color: str | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Name must not be empty.")
        return stripped

    @field_validator("locale")
    @classmethod
    def normalize_locale(cls, value: str) -> str:
        low = value.strip().lower()
        if low not in SUPPORTED_LOCALES:
            raise ValueError("locale is not a supported language.")
        return low

    @field_validator("header_color")
    @classmethod
    def validate_header_color(cls, value: str | None) -> str | None:
        from core.colors import normalize_hex_color

        if value is None:
            return None
        normalized = normalize_hex_color(value)
        if normalized is None:
            raise ValueError("header_color must be a valid #RGB or #RRGGBB hex value.")
        return normalized


class CategoryPatchRequest(BaseModel):
    """Patch category display name (one locale) and/or header color."""

    name: str | None = None
    locale: str | None = Field(default=None, min_length=2, max_length=2)
    header_color: str | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Name must not be empty.")
        return stripped

    @field_validator("locale")
    @classmethod
    def normalize_locale(cls, value: str | None) -> str | None:
        if value is None:
            return None
        low = value.strip().lower()
        if low not in SUPPORTED_LOCALES:
            raise ValueError("locale is not a supported language.")
        return low

    @field_validator("header_color")
    @classmethod
    def validate_header_color(cls, value: str | None) -> str | None:
        from core.colors import normalize_hex_color

        if value is None:
            return None
        normalized = normalize_hex_color(value)
        if normalized is None:
            raise ValueError("header_color must be a valid #RGB or #RRGGBB hex value.")
        return normalized

    @model_validator(mode="after")
    def validate_patch_fields(self) -> "CategoryPatchRequest":
        if self.name is not None and self.locale is None:
            raise ValueError("locale is required when name is provided.")
        return self


class LocalizedNameUpdateRequest(BaseModel):
    """Patch a display name for one UI locale (merges into translations JSON)."""

    name: str
    locale: str = Field(..., min_length=2, max_length=2)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Name must not be empty.")
        return stripped

    @field_validator("locale")
    @classmethod
    def normalize_locale(cls, value: str) -> str:
        low = value.strip().lower()
        if low not in SUPPORTED_LOCALES:
            raise ValueError("locale is not a supported language.")
        return low


class MenuUpdateRequest(BaseModel):
    """Rename the active menu: one locale (``name`` + ``locale``) and/or several at once
    (``translations``: ``{"he": "...", "en": "..."}``)."""

    name: str | None = None
    locale: str | None = Field(default=None, min_length=2, max_length=2)
    translations: dict[str, str] | None = None

    @model_validator(mode="after")
    def validate_names(self) -> "MenuUpdateRequest":
        self.names()
        return self

    def names(self) -> dict[str, str]:
        """Locale -> trimmed name. Raises ValueError when nothing usable was sent."""
        names: dict[str, str] = {}
        for code, value in (self.translations or {}).items():
            low = str(code).strip().lower()
            if low not in SUPPORTED_LOCALES:
                raise ValueError("translations keys must be supported language codes.")
            stripped = str(value or "").strip()
            if stripped:
                names[low] = stripped
        if self.name is not None:
            low = (self.locale or "").strip().lower()
            if low not in SUPPORTED_LOCALES:
                raise ValueError("locale is not a supported language.")
            stripped = self.name.strip()
            if not stripped:
                raise ValueError("Name must not be empty.")
            names[low] = stripped
        if not names:
            raise ValueError("Give a menu name for at least one language.")
        return names


class MenuItemCreateRequest(BaseModel):
    """Validated body for creating a menu item under a category."""

    name: str
    base_price: float = Field(..., ge=0)
    description: str | None = None
    image_url: str | None = None
    dietary_icons: list[str] = Field(default_factory=list)
    translations: dict[str, Any] | None = None
    sizes: list[SizePayload] | None = None

    _sizes = field_validator("sizes")(check_sizes)

    @field_validator("dietary_icons")
    @classmethod
    def validate_dietary_icons(cls, value: list[str]) -> list[str]:
        from core.dietary_icons import normalize_dietary_icons

        return normalize_dietary_icons(value)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Name must not be empty.")
        return stripped

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("image_url", mode="before")
    @classmethod
    def normalize_image_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            trimmed = value.strip()
            return trimmed or None
        return value


class ParsedItem(BaseModel):
    name_he: str
    name_en: str
    description_he: str | None = None
    description_en: str | None = None
    base_price: float


class ParsedCategory(BaseModel):
    name_he: str
    name_en: str
    items: list[ParsedItem] = Field(default_factory=list)


class ParsedMenu(BaseModel):
    categories: list[ParsedCategory] = Field(default_factory=list)


class SourceItem(BaseModel):
    """A scanned dish in one language (the draft's source language); other languages come later."""

    name: str
    description: str | None = None
    base_price: float
    sizes: list[str] = Field(default_factory=list)  # size names, translated with the dish


class SourceCategory(BaseModel):
    name: str
    items: list[SourceItem] = Field(default_factory=list)


class SourceMenu(BaseModel):
    """What the scan and the translation return: a single-language menu."""

    categories: list[SourceCategory] = Field(default_factory=list)


class MenuItemTranslationResult(BaseModel):
    name: str
    description: str = ""
    sizes: list[str] = Field(default_factory=list)


class RestaurantImportPayload(BaseModel):
    restaurant_name: str
    restaurant_slug: str
    categories: list[ParsedCategory] = Field(default_factory=list)
