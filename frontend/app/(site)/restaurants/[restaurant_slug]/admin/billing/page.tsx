import BillingPage from "../../../../../../components/admin/billing/BillingPage";

type Props = { params: Promise<{ restaurant_slug: string }> };

export default async function AdminBillingRoute({ params }: Props) {
  const { restaurant_slug } = await params;
  return <BillingPage restaurantSlug={restaurant_slug} />;
}
