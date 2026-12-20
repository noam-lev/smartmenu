from core.locales import LOCALES, SUPPORTED_LOCALES, clean_locale_list, is_supported_locale


def test_list_is_closed_and_has_the_core_languages() -> None:
    assert {"en", "he", "ar", "ru"} <= SUPPORTED_LOCALES
    assert len(SUPPORTED_LOCALES) == 15


def test_rtl_flags() -> None:
    assert LOCALES["he"] and LOCALES["ar"] and not LOCALES["en"]


def test_clean_locale_list_dedupes_and_drops_unknown() -> None:
    assert clean_locale_list(["HE", " en ", "he", "xx", 3, None]) == ["he", "en"]
    assert clean_locale_list("en") == []


def test_is_supported_locale() -> None:
    assert is_supported_locale("FR") and not is_supported_locale("xx") and not is_supported_locale(None)
