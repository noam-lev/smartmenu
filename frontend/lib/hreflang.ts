import { isLocaleCode } from "./locales";

export type IndexingInfo = {
  noindex?: boolean;
  default_locale?: string | null;
  locales?: string[];
};

/**
 * Canonical + hreflang links for a menu page. Languages are `?lang=` variants of one URL, and only
 * the restaurant's own languages are listed. A restaurant with a single language gets just a
 * canonical (hreflang adds nothing there).
 */
export function dinerAlternates(
  site: string,
  path: string,
  locales: readonly string[],
  defaultLocale: string | null | undefined,
  requested: string | null,
): { canonical?: string; languages?: Record<string, string> } {
  const supported: string[] = locales.filter(isLocaleCode);
  if (supported.length === 0) return {};
  const fallback = defaultLocale && supported.includes(defaultLocale) ? defaultLocale : supported[0];
  const url = (lang: string) => `${site}${path}?lang=${lang}`;
  const own = requested && supported.includes(requested) ? requested : fallback;
  if (supported.length < 2) return { canonical: url(own) };
  const languages: Record<string, string> = {};
  for (const code of supported) languages[code] = url(code);
  languages["x-default"] = url(fallback);
  return { canonical: url(own), languages };
}
