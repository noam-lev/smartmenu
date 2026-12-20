import type { Metadata } from "next";
import { buildApiUrl } from "../../../../../../lib/apiBase";
import { createClient } from "../../../../../../utils/supabase/server";
import { dinerAlternates, type IndexingInfo } from "../../../../../../lib/hreflang";
import { menuPath } from "../../../../../../lib/menuPath";
import { getSiteUrl } from "../../../../../../lib/siteUrl";
import { TenantDinerPage } from "../../../../tenant-diner-page";

type DinerMenuPageProps = {
  params: Promise<{
    restaurant_slug: string;
    menu_slug: string;
  }>;
  searchParams?: Promise<Record<string, string | string[] | undefined>>;
};

/** New restaurants stay out of search engines for their first days (restaurants.noindex_until). */
export async function generateMetadata({ params, searchParams }: DinerMenuPageProps): Promise<Metadata> {
  const { restaurant_slug, menu_slug } = await params;
  try {
    const res = await fetch(buildApiUrl(`/api/diner/menus/${encodeURIComponent(restaurant_slug)}/indexing`), {
      next: { revalidate: 300 },
    });
    if (res.ok) {
      const info = (await res.json()) as IndexingInfo;
      if (info.noindex) {
        return { robots: { index: false, follow: false } };
      }
      // hreflang only where it helps search: an indexable restaurant with more than one language.
      const requested = (await searchParams)?.lang;
      return {
        alternates: dinerAlternates(
          getSiteUrl(),
          menuPath(restaurant_slug, menu_slug),
          info.locales ?? [],
          info.default_locale,
          typeof requested === "string" ? requested : null,
        ),
      };
    }
  } catch {
    // Backend unavailable: fall back to the site-wide robots setting.
  }
  return {};
}

export default async function DinerMenuPage({ params }: DinerMenuPageProps) {
  const { restaurant_slug, menu_slug } = await params;

  let initialUserId: string | null = null;
  try {
    const supabase = await createClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();
    initialUserId = user?.id ?? null;
  } catch {
    // Auth unavailable — render as logged-out
  }

  return (
    <TenantDinerPage
      restaurantSlug={restaurant_slug}
      menuSlug={menu_slug}
      initialUserId={initialUserId}
    />
  );
}
