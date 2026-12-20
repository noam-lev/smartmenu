import type { Locale } from "../types/menu";
import { isLocaleCode } from "./locales";

/** Cookie that remembers the diner's language so the server can set <html lang/dir> on first paint. */
export const DINER_LANG_COOKIE = "tf_diner_lang";

/** "pt-BR" -> "pt", old "iw" -> "he"; null when it is not one of our languages. */
function localeFromTag(tag: string): Locale | null {
  const base = tag.trim().toLowerCase().split(/[-_]/)[0];
  const code = base === "iw" ? "he" : base;
  return isLocaleCode(code) ? code : null;
}

/** Browser languages (navigator.languages) that we support, in the browser's order, no repeats. */
export function parseBrowserLocales(tags: readonly string[] | null | undefined): Locale[] {
  const out: Locale[] = [];
  for (const tag of tags ?? []) {
    const code = localeFromTag(tag);
    if (code && !out.includes(code)) out.push(code);
  }
  return out;
}

/** An Accept-Language header ("fr-CH, fr;q=0.9, en;q=0.8") as supported languages, best first. */
export function parseAcceptLanguage(header: string | null | undefined): Locale[] {
  const ranked = (header ?? "")
    .split(",")
    .map((part, index) => {
      const [tag, ...params] = part.trim().split(";");
      const q = params.map((p) => p.trim()).find((p) => p.startsWith("q="));
      const weight = q ? Number.parseFloat(q.slice(2)) : 1;
      return { tag: tag ?? "", weight: Number.isFinite(weight) ? weight : 0, index };
    })
    .filter((entry) => entry.tag && entry.tag !== "*" && entry.weight > 0)
    .sort((a, b) => b.weight - a.weight || a.index - b.index);
  return parseBrowserLocales(ranked.map((entry) => entry.tag));
}

/** The first browser language the restaurant supports, or null. */
export function pickSupportedBrowserLocale(
  browser: readonly Locale[],
  supported: readonly Locale[] | null | undefined,
): Locale | null {
  if (!supported || supported.length === 0) return null;
  return browser.find((code) => supported.includes(code)) ?? null;
}
