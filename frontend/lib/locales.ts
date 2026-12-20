/**
 * The closed list of languages a restaurant can operate in (single source of truth on the
 * frontend). Mirrors backend/core/locales.py; tests/unit/locales.test.ts keeps them in sync.
 * Order is the order shown in language pickers.
 */
export const LOCALE_CODES = [
  "en",
  "he",
  "ar",
  "ru",
  "es",
  "fr",
  "de",
  "it",
  "pt",
  "tr",
  "zh",
  "ja",
  "ko",
  "hi",
  "uk",
] as const;

export type LocaleCode = (typeof LOCALE_CODES)[number];

type LocaleInfo = {
  /** The language's own name, shown in pickers and next to name inputs. */
  native: string;
  rtl: boolean;
};

export const LOCALE_INFO: Record<LocaleCode, LocaleInfo> = {
  en: { native: "English", rtl: false },
  he: { native: "עברית", rtl: true },
  ar: { native: "العربية", rtl: true },
  ru: { native: "Русский", rtl: false },
  es: { native: "Español", rtl: false },
  fr: { native: "Français", rtl: false },
  de: { native: "Deutsch", rtl: false },
  it: { native: "Italiano", rtl: false },
  pt: { native: "Português", rtl: false },
  tr: { native: "Türkçe", rtl: false },
  zh: { native: "中文", rtl: false },
  ja: { native: "日本語", rtl: false },
  ko: { native: "한국어", rtl: false },
  hi: { native: "हिन्दी", rtl: false },
  uk: { native: "Українська", rtl: false },
};

const CODE_SET: ReadonlySet<string> = new Set(LOCALE_CODES);

export function isLocaleCode(value: unknown): value is LocaleCode {
  return typeof value === "string" && CODE_SET.has(value);
}

export function localeNativeName(code: string): string {
  return isLocaleCode(code) ? LOCALE_INFO[code].native : code;
}

export function isRtlCode(code: string): boolean {
  return isLocaleCode(code) && LOCALE_INFO[code].rtl;
}
