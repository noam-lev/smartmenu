"use client";

import { ArrowLeft } from "lucide-react";
import { useCallback, useState } from "react";

import BillTicket from "./BillTicket";
import { useDialogs } from "@/context/DialogProvider";
import { bill, isReady, liveOrders } from "@/lib/floor";
import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import {
  closeTable, markCallHandled, markServed, OwnerApiError, setOrderStatus, type Floor, type RestaurantOrder,
} from "@/lib/ownerOrdersApi";
import { formatCurrency } from "@/utils/currency";
import type { Locale } from "@/types/menu";

type Props = {
  slug: string;
  table: number;
  floor: Floor;
  t: OrdersMessages;
  locale: Locale;
  rtl: boolean;
  canOrder: boolean;
  refresh: () => Promise<void>;
  onBack: () => void;
  onAddOrder: () => void;
};

/** One table: its calls, its orders, the bill, and closing it. */
export default function TableView({ slug, table, floor, t, locale, rtl, canOrder, refresh, onBack, onAddOrder }: Props) {
  const { alert, confirm } = useDialogs();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [printing, setPrinting] = useState(false);
  const donePrinting = useCallback(() => setPrinting(false), []);

  const orders = liveOrders(floor.sessions.find((s) => s.table_number === table));
  const calls = floor.calls.filter((c) => c.table_number === table);
  const { rows, total, tax } = bill(orders);
  const currency = orders[0]?.currency ?? "ILS";
  const money = (value: number) => formatCurrency(value, currency, locale);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    }
    await refresh();
    setBusy(false);
  }

  async function close() {
    const refuse = (message: string) => alert({ title: t.closeTable, message });
    if (orders.some((o) => o.status === "new")) return refuse(t.closePending);
    const unserved = orders.some((o) => !o.served_at);
    const message = unserved ? t.closeUnserved : fill(t.closeConfirm, table);
    if (!(await confirm({ title: t.closeTable, message, variant: unserved ? "danger" : "primary" }))) return;
    await run(async () => {
      try {
        await closeTable(slug, table, unserved);
      } catch (e) {
        // Something changed on the table since the last refresh.
        if (e instanceof OwnerApiError && e.code === "unserved") return void refuse(t.closeUnserved);
        if (e instanceof OwnerApiError && e.code === "pending_orders") return void refuse(t.closePending);
        throw e;
      }
      onBack();
    });
  }

  const status = (o: RestaurantOrder) =>
    o.status === "new" ? t.columnNew : o.served_at ? t.served : isReady(o) ? t.stateReady : t.columnInProgress;
  const button = "min-h-[44px] rounded-xl px-4 text-sm font-semibold disabled:opacity-50";
  const card = "rounded-2xl border border-zinc-200 bg-white p-3 shadow-sm";

  return (
    <div className="mx-auto max-w-xl space-y-3">
      <button type="button" onClick={onBack} className="inline-flex min-h-[44px] items-center gap-1.5 text-sm font-semibold text-zinc-600">
        <ArrowLeft className={`h-4 w-4 ${rtl ? "rotate-180" : ""}`} aria-hidden />
        {t.tabTables}
      </button>
      <h2 className="text-2xl font-bold text-zinc-900">{fill(t.table, table)}</h2>
      {error ? <p role="alert" className="text-sm font-semibold text-red-600">{error}</p> : null}

      {calls.map((c) => (
        <div key={c.id} className="flex items-center justify-between gap-2 rounded-2xl border border-red-300 bg-red-50 p-3">
          <span className="text-sm font-bold text-red-900">{c.kind === "bill" ? t.callBill : t.callWaiter}</span>
          <button type="button" disabled={busy} onClick={() => void run(() => markCallHandled(slug, c.id))} className={`${button} bg-zinc-900 text-white`}>
            {t.handled}
          </button>
        </div>
      ))}

      {orders.map((o) => (
        <article key={o.id} className={card}>
          <header className="flex items-center justify-between text-sm">
            <span className="font-bold text-zinc-900">#{o.display_number}{o.guest_label ? ` · ${o.guest_label}` : ""}</span>
            <span className="font-semibold text-zinc-500">{status(o)}</span>
          </header>
          <ul className="my-2 text-sm text-zinc-900">
            {o.lines.map((line) => (
              <li key={line.id}>
                {line.quantity} × {line.name_snapshot}
                {line.modifier_snapshot?.length ? <span className="text-xs text-zinc-500"> ({line.modifier_snapshot.map((m) => m.name).join(", ")})</span> : null}
                {line.notes ? <span className="text-xs text-amber-700"> · {line.notes}</span> : null}
              </li>
            ))}
          </ul>
          {o.notes ? <p className="mb-2 rounded-lg bg-amber-50 p-2 text-sm text-amber-900">{o.notes}</p> : null}
          {o.status === "new" ? (
            <div className="flex gap-2">
              <button type="button" disabled={busy} onClick={() => void run(() => setOrderStatus(slug, o.id, "in_progress"))} className={`${button} flex-1 bg-zinc-900 text-white`}>
                {t.accept}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  if (await confirm({ title: t.cancel, message: fill(t.cancelConfirm, o.display_number), variant: "danger" })) {
                    await run(() => setOrderStatus(slug, o.id, "cancelled"));
                  }
                }}
                className={`${button} text-red-600`}
              >
                {t.cancel}
              </button>
            </div>
          ) : !o.served_at ? (
            <button type="button" disabled={busy} onClick={() => void run(() => markServed(slug, o.id))} className={`${button} w-full ${isReady(o) ? "bg-emerald-600 text-white" : "border border-zinc-200 text-zinc-700"}`}>
              {t.markServed}
            </button>
          ) : null}
        </article>
      ))}

      {rows.length ? (
        <section className={card}>
          <h3 className="text-base font-semibold text-zinc-900">{t.billTitle}</h3>
          <ul className="my-2 space-y-1 text-sm">
            {rows.map((row) => (
              <li key={row.key} className="flex justify-between gap-2">
                <span className="min-w-0">
                  {row.quantity} × {row.name}
                  {row.extras ? <span className="text-xs text-zinc-500"> ({row.extras})</span> : null}
                </span>
                <span className="shrink-0 tabular-nums">{money(row.total)}</span>
              </li>
            ))}
          </ul>
          {tax ? <p className="flex justify-between text-sm text-zinc-600"><span>{t.taxWord}</span><span>{money(tax)}</span></p> : null}
          <p className="flex justify-between border-t border-zinc-100 pt-2 text-lg font-bold text-zinc-900">
            <span>{t.total}</span>
            <span className="tabular-nums">{money(total)}</span>
          </p>
          <button type="button" onClick={() => setPrinting(true)} className={`${button} mt-2 w-full border border-zinc-200 text-zinc-700`}>
            {t.printBill}
          </button>
        </section>
      ) : (
        <p className="text-sm text-zinc-400">{t.tableEmpty}</p>
      )}

      {canOrder ? (
        <button type="button" onClick={onAddOrder} className={`${button} w-full bg-zinc-900 text-white`}>
          {t.addToTable}
        </button>
      ) : null}
      {orders.length ? (
        <button type="button" disabled={busy} onClick={() => void close()} className={`${button} w-full border border-red-300 text-red-700`}>
          {t.closeTable}
        </button>
      ) : null}
      {printing ? (
        <BillTicket table={table} rows={rows} total={total} tax={tax} currency={currency} t={t} locale={locale} rtl={rtl} onDone={donePrinting} />
      ) : null}
    </div>
  );
}
