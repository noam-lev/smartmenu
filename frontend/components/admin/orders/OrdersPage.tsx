"use client";

import { ArrowLeft } from "lucide-react";
import { useEffect, useState } from "react";

import LiveOrders from "./LiveOrders";
import OrderHistory from "./OrderHistory";
import OrderSettingsForm from "./OrderSettingsForm";
import TaxSettingsForm from "./TaxSettingsForm";
import { useTenantLocale } from "@/context/TenantLocaleContext";
import { ordersMessages } from "@/lib/ordersI18n";
import { fetchOrderingSettings, type OrderingSettingsView } from "@/lib/ownerOrdersApi";
import { tenantHref } from "@/lib/tenantLocale";

type Tab = "live" | "history" | "tax" | "settings";

export default function OrdersPage({ restaurantSlug }: { restaurantSlug: string }) {
  const { locale, isRtl } = useTenantLocale();
  const t = ordersMessages(locale);
  const [view, setView] = useState<OrderingSettingsView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chosenTab, setTab] = useState<Tab | null>(null);

  useEffect(() => {
    fetchOrderingSettings(restaurantSlug)
      .then(setView)
      .catch((e: Error) => setError(e.message));
  }, [restaurantSlug]);

  const enabled = view ? Object.values(view.ordering.channels).some(Boolean) : false;
  // A restaurant that has not set ordering up yet lands on the settings.
  const tab: Tab = chosenTab ?? (view && !enabled ? "settings" : "live");

  return (
    <main dir={isRtl ? "rtl" : "ltr"} lang={locale} className="min-h-[100dvh] bg-zinc-50 px-4 pb-16 pt-3">
      <div className="mx-auto max-w-6xl">
        <a href={tenantHref(`/${encodeURIComponent(restaurantSlug)}/admin`, locale)} className="inline-flex min-h-[44px] items-center gap-1.5 text-sm font-semibold text-zinc-600">
          <ArrowLeft className={`h-4 w-4 ${isRtl ? "rotate-180" : ""}`} aria-hidden />
          {t.back}
        </a>
        <h1 className="text-2xl font-bold text-zinc-900">{t.title}</h1>
        <div className="my-3 inline-flex rounded-xl border border-zinc-200 bg-white p-1 text-sm">
          {([["live", t.tabLive], ["history", t.tabHistory], ["tax", t.taxTitle], ["settings", t.tabSettings]] as const).map(([key, text]) => (
            <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}
              className={`min-h-[40px] rounded-lg px-4 font-semibold ${tab === key ? "bg-zinc-900 text-white" : "text-zinc-600"}`}>
              {text}
            </button>
          ))}
        </div>
        {error ? <p role="alert" className="text-sm text-red-600">{error}</p> : null}
        {view && !view.allowed ? <p className="mb-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t.notAllowed}</p> : null}
        {view && view.allowed && !enabled && tab !== "settings" ? <p className="mb-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t.settingsOff}</p> : null}
        {!view ? null : tab === "live" ? (
          <LiveOrders slug={restaurantSlug} t={t} locale={locale} rtl={isRtl} />
        ) : tab === "history" ? (
          <OrderHistory slug={restaurantSlug} t={t} locale={locale} rtl={isRtl} />
        ) : tab === "tax" ? (
          <TaxSettingsForm slug={restaurantSlug} t={t} locale={locale} view={view} onSaved={setView} />
        ) : (
          <OrderSettingsForm slug={restaurantSlug} t={t} locale={locale} view={view} onSaved={setView} />
        )}
      </div>
    </main>
  );
}
