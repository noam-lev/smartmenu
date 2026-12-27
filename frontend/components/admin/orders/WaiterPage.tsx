"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

import FloorTab from "./FloorTab";
import LiveOrders from "./LiveOrders";
import AuthPanel, { type AuthIntent } from "@/components/start/AuthPanel";
import { useTenantLocale } from "@/context/TenantLocaleContext";
import { useAuthUser } from "@/hooks/useAuthUser";
import { fill, ordersMessages, type OrdersMessages } from "@/lib/ordersI18n";
import { fetchStaffContext, OwnerApiError, type StaffContext } from "@/lib/ownerOrdersApi";
import { readWaiterReturn, staffMenuPath } from "@/lib/staffMode";
import { tenantHref } from "@/lib/tenantLocale";
import { createClient } from "@/utils/supabase/client";

export default function WaiterPage({ restaurantSlug }: { restaurantSlug: string }) {
  const { locale, isRtl } = useTenantLocale();
  const t = ordersMessages(locale);
  const { userId, isLoading } = useAuthUser();
  const [context, setContext] = useState<StaffContext | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [chosenTab, setTab] = useState<"tables" | "new" | "orders" | null>(null);
  // Coming back from waiter mode: the table it was for, and the order that was sent.
  // The server renders without a query, so it is read in a way hydration allows.
  const search = useSyncExternalStore(() => () => {}, () => window.location.search, () => "");
  const returned = readWaiterReturn(search);
  const email = new URLSearchParams(search).get("email") ?? "";
  const [chosenTable, setTable] = useState<number | null | undefined>(undefined);
  const table = chosenTable === undefined ? returned.table : chosenTable;
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [intent, setIntent] = useState<AuthIntent>("login");
  const newOrder = (forTable: number | null) =>
    window.location.assign(tenantHref(staffMenuPath(restaurantSlug, forTable), locale));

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
          {userId ? (
            <div className="flex gap-4 text-sm text-zinc-500">
              <button type="button" onClick={() => setPasswordOpen((open) => !open)} className="min-h-[44px] underline">{t.setPassword}</button>
              <button type="button" onClick={signOut} className="min-h-[44px] underline">{t.signOut}</button>
            </div>
          ) : null}
        </div>
        {userId && passwordOpen ? <PasswordForm t={t} onDone={() => setPasswordOpen(false)} /> : null}
        {returned.sent ? (
          <p role="status" className="mt-2 rounded-xl bg-emerald-50 p-3 text-sm font-semibold text-emerald-800">{fill(t.sentNumber, returned.sent)}</p>
        ) : null}
        {isLoading ? null : !userId ? (
          <div className="mx-auto mt-6 max-w-sm">
            <AuthPanel nextPath={`/restaurants/${restaurantSlug}/waiter`} lang={locale === "he" ? "he" : "en"} intent={intent} onIntentChange={setIntent} staff initialEmail={email} />
          </div>
        ) : error ? (
          <p role="alert" className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{error === "no_access" ? t.noAccess : error}</p>
        ) : context ? (
          <div className="mt-3">
            {tab === "tables" ? (
              <FloorTab slug={restaurantSlug} t={t} locale={locale} rtl={isRtl} count={context.table_count}
                canOrder={context.can_order} table={table} onSelect={setTable} onAddOrder={() => (context.can_order ? newOrder(table) : setTab("new"))} onOpenOrders={() => setTab("orders")} />
            ) : tab === "orders" ? (
              <LiveOrders slug={restaurantSlug} t={t} locale={locale} rtl={isRtl} waiter />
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
                if (key === "new" && context.can_order) return newOrder(null);
                setTable(null);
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

/** A password is optional: the emailed code and Google keep working. */
function PasswordForm({ t, onDone }: { t: OrdersMessages; onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    const { error } = await createClient().auth.updateUser({ password });
    setBusy(false);
    setMessage(error ? { text: error.message, ok: false } : { text: t.passwordSaved, ok: true });
    if (!error) window.setTimeout(onDone, 2000);
  }

  return (
    <form onSubmit={(e) => void save(e)} className="mt-2 flex flex-wrap gap-2">
      <input type="password" required minLength={8} autoComplete="new-password" dir="ltr" value={password}
        onChange={(e) => setPassword(e.target.value)} placeholder={t.newPassword} aria-label={t.newPassword}
        className="min-w-0 flex-1 rounded-xl border border-zinc-200 bg-white px-3 py-2 text-base" />
      <button type="submit" disabled={busy} className="rounded-xl bg-zinc-900 px-4 text-sm font-semibold text-white disabled:bg-zinc-300">{t.savePassword}</button>
      {message ? <p role="status" className={`w-full text-sm ${message.ok ? "text-emerald-700" : "text-red-600"}`}>{message.text}</p> : null}
    </form>
  );
}
