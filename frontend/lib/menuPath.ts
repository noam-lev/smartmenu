/**
 * Diner menu URLs live under /restaurants/<restaurant>/menus/<menu>. The bare /<restaurant>
 * path is reserved for the restaurant's own site and, for now, redirects here so
 * QR codes printed with the old URL keep working.
 */
/** Slug of menus created before menu slugs existed; any unknown slug lands on the active menu. */
export const DEFAULT_MENU_SLUG = "main-menu";

/**
 * Reserved menu segment meaning "whatever the schedule says right now". QR codes and the
 * main-menu chip use it, so they keep working as the menu changes during the day.
 */
export const FOLLOW_SCHEDULE_SLUG = "current";

export function menuPath(restaurantSlug: string, menuSlug: string = DEFAULT_MENU_SLUG): string {
  return `/restaurants/${encodeURIComponent(restaurantSlug)}/menus/${encodeURIComponent(menuSlug)}`;
}

/** Keep the query string (?table=, ?lang=) when sending an old link to the menu. */
export function legacyMenuRedirect(
  restaurantSlug: string,
  searchParams: Record<string, string | string[] | undefined>,
): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(searchParams)) {
    if (Array.isArray(value)) value.forEach((v) => query.append(key, v));
    else if (value !== undefined) query.set(key, value);
  }
  const qs = query.toString();
  return qs ? `${menuPath(restaurantSlug)}?${qs}` : menuPath(restaurantSlug);
}
