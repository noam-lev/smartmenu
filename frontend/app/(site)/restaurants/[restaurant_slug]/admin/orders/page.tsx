import OrdersPage from "../../../../../../components/admin/orders/OrdersPage";

type Props = { params: Promise<{ restaurant_slug: string }> };

export default async function AdminOrdersRoute({ params }: Props) {
  const { restaurant_slug } = await params;
  return <OrdersPage restaurantSlug={restaurant_slug} />;
}
