"use client";

import { useEffect, useState } from "react";

import FloorTab from "./FloorTab";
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
  const [chosenTab, setTab] = useState<"tables" | "new" | "orders" | null>(null);
  const [table, setTable] = useState<number | null>(null);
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

  // Restaurants with tables start on the table map, the others on the order list.
  const hasTables = Boolean(context?.tables);
  const tab = chosenTab ?? (hasTables ? "tables" : "orders");
  const tabs = [
    ...(hasTables ? ([["tables", t.tabTables]] as const) : []),
    ["new", t.newOrder],
    ["orders", t.ordersTab],
  ] as const;

  const signOut = () => void createClient().auth.signOut().then(() => window.location.reload());

  return (
    <main dir={isRtl ? "rtl" : "ltr"} lang={locale} className="min-h-[100dvh] bg-zinc-50 px-4 pb-24 pt-3">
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
          <div className="mt-3">
            {tab === "tables" ? (
              <FloorTab slug={restaurantSlug} t={t} locale={locale} rtl={isRtl} count={context.table_count}
                canOrder={context.can_order} table={table} onSelect={setTable} onAddOrder={() => setTab("new")} onOpenOrders={() => setTab("orders")} />
            ) : tab === "orders" ? (
              <LiveOrders slug={restaurantSlug} t={t} locale={locale} rtl={isRtl} waiter />
            ) : context.can_order ? (
              <WaiterOrder key={table ?? "none"} slug={restaurantSlug} t={t} locale={locale}
                tableCount={context.table_count} initialTable={table} />
            ) : (
              <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t.waiterOff}</p>
            )}
          </div>
        ) : null}
      </div>
      {context && !error ? (
        <nav className="fixed inset-x-0 bottom-0 z-30 flex border-t border-zinc-200 bg-white pb-[env(safe-area-inset-bottom)]">
          {tabs.map(([key, text]) => (
            <button key={key} type="button" aria-pressed={tab === key}
              onClick={() => {
                // Tapping "new order" from the bar starts clean; from a table it keeps its number.
                if (key !== "new" || tab !== "tables") setTable(null);
                setTab(key);
              }}
              className={`min-h-[56px] flex-1 text-sm font-semibold ${tab === key ? "border-t-2 border-zinc-900 text-zinc-900" : "text-zinc-500"}`}>
              {text}
            </button>
          ))}
        </nav>
      ) : null}
    </main>
  );
}
