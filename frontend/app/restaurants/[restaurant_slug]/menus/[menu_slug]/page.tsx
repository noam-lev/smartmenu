import { notFound } from "next/navigation";
import { DEFAULT_MENU_SLUG } from "../../../../../lib/menuPath";
import { createClient } from "../../../../../utils/supabase/server";
import { TenantDinerPage } from "../../../../tenant-diner-page";

type DinerMenuPageProps = {
  params: Promise<{
    restaurant_slug: string;
    menu_slug: string;
  }>;
};

export default async function DinerMenuPage({ params }: DinerMenuPageProps) {
  const { restaurant_slug, menu_slug } = await params;

  // One active menu per restaurant for now; named menus come with multi-menu support.
  if (menu_slug !== DEFAULT_MENU_SLUG) {
    notFound();
  }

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
      initialUserId={initialUserId}
    />
  );
}
