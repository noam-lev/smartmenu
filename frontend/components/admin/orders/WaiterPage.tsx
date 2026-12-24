"use client";

import { useEffect, useState } from "react";

import LiveOrders from "./LiveOrders";
import WaiterOrder from "./WaiterOrder";
import AuthPanel, { type AuthIntent } from "@/components/start/AuthPanel";
import { useTenantLocale } from "@/context/TenantLocaleContext";
import { useAuthUser } from "@/hooks/useAuthUser";
import { ordersMessages } from "@/lib/ordersI18n";
import { fetchStaffContext, OwnerApiError, type StaffContext } from "@/lib/ownerOrdersApi";
import { createClient } from "@/utils/supabase/client";

export default function WaiterPage({ restaurantSlug }: { restaurantSlug: string }) {
  const { locale, isRtl } = useTenantLocale();
  const t = ordersMessages(locale);
  const { userId, isLoading } = useAuthUser();
  const [context, setContext] = useState<StaffContext | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"new" | "orders">("new");
  const [intent, setIntent] = useState<AuthIntent>("login");

  useEffect(() => {
    if (!userId) return;
    fetchStaffContext(restaurantSlug)
      .then((c) => {
        setContext(c);
        setError(null);
      })
      .catch((e: Error) => setError(e instanceof OwnerApiError && e.status === 403 ? "no_access" : e.message));
  }, [restaurantSlug, userId]);

  const signOut = () => void createClient().auth.signOut().then(() => window.location.reload());

  return (
    <main dir={isRtl ? "rtl" : "ltr"} lang={locale} className="min-h-[100dvh] bg-zinc-50 px-4 pb-16 pt-3">
      <div className="mx-auto max-w-6xl">
        <div className="flex items-center justify-between gap-2">
          <h1 className="text-2xl font-bold text-zinc-900">{t.waiterTitle}</h1>
          {userId ? <button type="button" onClick={signOut} className="min-h-[44px] text-sm text-zinc-500 underline">{t.signOut}</button> : null}
        </div>
        {isLoading ? null : !userId ? (
          <div className="mx-auto mt-6 max-w-sm">
            <AuthPanel nextPath={`/restaurants/${restaurantSlug}/waiter`} lang={locale === "he" ? "he" : "en"} intent={intent} onIntentChange={setIntent} />
          </div>
        ) : error ? (
          <p role="alert" className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{error === "no_access" ? t.noAccess : error}</p>
        ) : context ? (
          <>
            <div className="my-3 inline-flex rounded-xl border border-zinc-200 bg-white p-1 text-sm">
              {([["new", t.newOrder], ["orders", t.ordersTab]] as const).map(([key, text]) => (
                <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}
                  className={`min-h-[40px] rounded-lg px-4 font-semibold ${tab === key ? "bg-zinc-900 text-white" : "text-zinc-600"}`}>
                  {text}
                </button>
              ))}
            </div>
            {tab === "orders" ? (
              <LiveOrders slug={restaurantSlug} t={t} locale={locale} rtl={isRtl} canBlock={false} />
            ) : context.can_order ? (
              <WaiterOrder slug={restaurantSlug} t={t} locale={locale} tableCount={context.table_count} />
            ) : (
              <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t.waiterOff}</p>
            )}
          </>
        ) : null}
      </div>
    </main>
  );
}
