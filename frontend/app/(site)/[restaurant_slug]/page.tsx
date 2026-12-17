import { redirect } from "next/navigation";
import { legacyMenuRedirect } from "../../../lib/menuPath";

type RestaurantRootPageProps = {
  params: Promise<{ restaurant_slug: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

/**
 * /<restaurant> is reserved for the restaurant's site. Until that exists it sends
 * diners to the menu (temporary redirect, so printed QR codes keep working and the
 * path can later serve the site).
 */
export default async function RestaurantRootPage({ params, searchParams }: RestaurantRootPageProps) {
  const { restaurant_slug } = await params;
  redirect(legacyMenuRedirect(restaurant_slug, await searchParams));
}
