import MenuManagementPage from "../../../../../../components/admin/menus/MenuManagementPage";

type AdminMenusRouteProps = {
  params: Promise<{
    restaurant_slug: string;
  }>;
};

export default async function AdminMenusRoute({ params }: AdminMenusRouteProps) {
  const { restaurant_slug } = await params;
  return <MenuManagementPage restaurantSlug={restaurant_slug} />;
}
