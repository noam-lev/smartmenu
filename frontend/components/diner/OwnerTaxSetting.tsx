"use client";

import { useEffect, useState } from "react";

import TaxSettingsForm from "@/components/admin/orders/TaxSettingsForm";
import { ordersMessages } from "@/lib/ordersI18n";
import { fetchOrderingSettings, type OrderingSettingsView } from "@/lib/ownerOrdersApi";
import type { Locale } from "@/types/menu";

/** Tax, under the drawer's settings. */
export default function OwnerTaxSetting({
  locale, restaurantSlug, onSaved,
}: {
  locale: Locale;
  restaurantSlug: string;
  onSaved: (settings: Record<string, unknown>) => void;
}) {
  const [view, setView] = useState<OrderingSettingsView | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchOrderingSettings(restaurantSlug)
      .then(setView)
      .catch((e: Error) => setError(e.message));
  }, [restaurantSlug]);

  return (
    <div className="p-4">
      {error ? <p role="alert" className="text-sm text-red-600">{error}</p> : null}
      {view ? (
        <TaxSettingsForm
          slug={restaurantSlug}
          t={ordersMessages(locale)}
          locale={locale}
          view={view}
          onSaved={(next) => {
            setView(next);
            // The open menu's cart shows the new tax without a reload.
            onSaved({ tax: next.tax });
          }}
        />
      ) : null}
    </div>
  );
}
