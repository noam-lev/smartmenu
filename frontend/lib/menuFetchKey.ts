import type { Locale } from "../types/menu";

/**
 * The language a diner-menu response is rendered in: the one we asked for, or the
 * restaurant default when we asked for none (the server does the same).
 */
export function effectiveMenuLang(
  requested: Locale | undefined,
  restaurantDefault: Locale | undefined,
): Locale | undefined {
  return requested ?? restaurantDefault;
}

/**
 * Whether a new diner-menu request is needed. After the first load the locale context
 * canonicalizes the URL (adds ?lang=) and learns the restaurant default; both change
 * the hook's inputs but not the content, so refetching then only re-shows the spinner.
 */
export function needsMenuFetch(input: {
  slug: string;
  requestedLang: Locale | undefined;
  loaded: { slug: string; lang: Locale | undefined } | null;
}): boolean {
  if (!input.loaded || input.loaded.slug !== input.slug) {
    return true;
  }
  if (input.requestedLang === undefined) {
    return false;
  }
  return input.requestedLang !== input.loaded.lang;
}
