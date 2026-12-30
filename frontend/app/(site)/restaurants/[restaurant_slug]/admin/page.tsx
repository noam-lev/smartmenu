import { TenantAdminPage } from "../../../tenant-admin-page";

type AdminSlugPageProps = {
  params: Promise<{
    restaurant_slug: string;
  }>;
  searchParams: Promise<{ menu?: string | string[] }>;
};

export default async function AdminSlugPage({ params, searchParams }: AdminSlugPageProps) {
  const { restaurant_slug } = await params;
  const { menu } = await searchParams;
  const menuSlug = (Array.isArray(menu) ? menu[0] : menu)?.trim().toLowerCase() || null;
  return <TenantAdminPage restaurantSlug={restaurant_slug} menuSlug={menuSlug} />;
}
