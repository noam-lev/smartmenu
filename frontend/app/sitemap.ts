import type { MetadataRoute } from "next";
import { buildApiUrl } from "@/lib/apiBase";
import { indexingAllowed } from "@/lib/landingSeo";
import { DEFAULT_MENU_SLUG, menuPath } from "@/lib/menuPath";
import { getSiteUrl } from "@/lib/siteUrl";

type SitemapRestaurant = { slug: string; default_locale?: string | null; locales?: string[] };

/** Restaurant menus a search engine may index, one entry per restaurant with its own languages. */
async function restaurantEntries(site: string): Promise<MetadataRoute.Sitemap> {
  if (!indexingAllowed()) return [];
  try {
    const res = await fetch(buildApiUrl("/api/diner/sitemap"), { next: { revalidate: 3600 } });
    if (!res.ok) return [];
    const { restaurants } = (await res.json()) as { restaurants?: SitemapRestaurant[] };
    return (restaurants ?? []).map((r) => {
      const base = `${site}${menuPath(r.slug, DEFAULT_MENU_SLUG)}`;
      const locales = r.locales?.length ? r.locales : r.default_locale ? [r.default_locale] : [];
      const fallback = r.default_locale && locales.includes(r.default_locale) ? r.default_locale : locales[0];
      const languages: Record<string, string> = {};
      if (locales.length > 1) {
        for (const code of locales) languages[code] = `${base}?lang=${code}`;
        languages["x-default"] = `${base}?lang=${fallback}`;
      }
      return {
        url: fallback ? `${base}?lang=${fallback}` : base,
        changeFrequency: "weekly" as const,
        priority: 0.6,
        ...(locales.length > 1 ? { alternates: { languages } } : {}),
      };
    });
  } catch {
    return [];
  }
}

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const site = getSiteUrl();
  // The marketing pages exist in the app's two interface languages only.
  const alternates = { languages: { en: `${site}/en`, he: `${site}/he` } };
  return [
    { url: `${site}/en`, changeFrequency: "weekly", priority: 1, alternates },
    { url: `${site}/he`, changeFrequency: "weekly", priority: 1, alternates },
    { url: `${site}/terms`, changeFrequency: "yearly", priority: 0.3 },
    { url: `${site}/privacy`, changeFrequency: "yearly", priority: 0.3 },
    ...(await restaurantEntries(site)),
  ];
}
