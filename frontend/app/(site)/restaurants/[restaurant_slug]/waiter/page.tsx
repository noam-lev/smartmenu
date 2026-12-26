import WaiterPage from "../../../../../components/admin/orders/WaiterPage";
import { DialogProvider } from "../../../../../context/DialogProvider";

type Props = { params: Promise<{ restaurant_slug: string }> };

export default async function WaiterRoute({ params }: Props) {
  const { restaurant_slug } = await params;
  return (
    <DialogProvider>
      <WaiterPage restaurantSlug={restaurant_slug} />
    </DialogProvider>
  );
}
