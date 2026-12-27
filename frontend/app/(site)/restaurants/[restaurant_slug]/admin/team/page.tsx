import TeamPage from "../../../../../../components/admin/team/TeamPage";

type Props = { params: Promise<{ restaurant_slug: string }> };

export default async function AdminTeamRoute({ params }: Props) {
  const { restaurant_slug } = await params;
  return <TeamPage restaurantSlug={restaurant_slug} />;
}
