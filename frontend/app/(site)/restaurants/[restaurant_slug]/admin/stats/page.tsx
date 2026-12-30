import StatsPage from "../../../../../../components/admin/stats/StatsPage";

type Props = { params: Promise<{ restaurant_slug: string }> };

export default async function AdminStatsRoute({ params }: Props) {
  const { restaurant_slug } = await params;
  return <StatsPage restaurantSlug={restaurant_slug} />;
}
