"use client";

import { useCallback, useState } from "react";
import { Volume2, VolumeX } from "lucide-react";

import OrderCard from "./OrderCard";
import OrderTicket from "./OrderTicket";
import { useLiveOrders } from "./useLiveOrders";
import { useDialogs } from "@/context/DialogProvider";
import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import { blockOrderSender, markCallHandled, setOrderStatus, type RestaurantOrder } from "@/lib/ownerOrdersApi";
import type { Locale } from "@/types/menu";

type Props = { slug: string; t: OrdersMessages; locale: Locale; rtl: boolean; canBlock?: boolean };

export default function LiveOrders({ slug, t, locale, rtl, canBlock = true }: Props) {
  const { snapshot, error, stale, sound, enableSound, refresh } = useLiveOrders(slug);
  const { confirm } = useDialogs();
  const [movingId, setMovingId] = useState<string | null>(null);
  const [printing, setPrinting] = useState<RestaurantOrder | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const donePrinting = useCallback(() => setPrinting(null), []);

  async function act(order: RestaurantOrder, run: () => Promise<unknown>) {
    setMovingId(order.id);
    setActionError(null);
    try {
      await run();
    } catch (e) {
      setActionError((e as Error).message);
    }
    await refresh();
    setMovingId(null);
  }

  const columns = [
    { title: t.columnNew, orders: snapshot?.orders.filter((o) => o.status === "new") ?? [] },
    { title: t.columnInProgress, orders: snapshot?.orders.filter((o) => o.status === "in_progress") ?? [] },
    {
      title: t.columnDone,
      orders: (snapshot?.orders.filter((o) => o.status === "completed" || o.status === "cancelled") ?? []).reverse(),
    },
  ];

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className={`flex items-center gap-2 text-sm ${stale ? "font-semibold text-red-600" : "text-zinc-500"}`} role="status">
          <span className={`h-2.5 w-2.5 rounded-full ${stale ? "bg-red-600" : "bg-emerald-500"}`} />
          {stale ? t.disconnected : t.connected}
        </p>
        <button
          type="button"
          onClick={enableSound}
          className={`inline-flex min-h-[44px] items-center gap-2 rounded-xl border px-3 text-sm font-semibold ${
            sound ? "border-zinc-200 text-zinc-600" : "border-amber-400 bg-amber-50 text-amber-900"
          }`}
        >
          {sound ? <Volume2 className="h-4 w-4" aria-hidden /> : <VolumeX className="h-4 w-4" aria-hidden />}
          {sound ? t.soundOn : t.soundOff}
        </button>
      </div>
      {snapshot?.busy ? <p className="mb-3 rounded-xl bg-red-50 p-3 text-sm font-semibold text-red-800">{t.busy}</p> : null}
      {actionError || error ? <p role="alert" className="mb-3 text-sm text-red-600">{actionError ?? error}</p> : null}
      {snapshot?.calls?.length ? (
        <ul className="mb-4 flex flex-wrap gap-2">
          {snapshot.calls.map((c) => (
            <li key={c.id} className="flex items-center gap-3 rounded-2xl border border-sky-300 bg-sky-50 py-2 pe-2 ps-3">
              <span className="text-sm font-bold text-sky-900">
                {fill(t.table, c.table_number)} · {c.kind === "bill" ? t.callBill : t.callWaiter}
              </span>
              <button
                type="button"
                className="min-h-[40px] rounded-xl bg-zinc-900 px-3 text-sm font-semibold text-white"
                onClick={() => void markCallHandled(slug, c.id).catch((e: Error) => setActionError(e.message)).then(refresh)}
              >
                {t.handled}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="grid gap-4 md:grid-cols-3">
        {columns.map((column, index) => (
          <section key={column.title} aria-label={column.title}>
            <h2 className="mb-2 text-sm font-bold text-zinc-700">
              {column.title} <span className="text-zinc-400">({column.orders.length})</span>
            </h2>
            <div className="space-y-3">
              {column.orders.length === 0 && index === 0 ? <p className="text-sm text-zinc-400">{t.none}</p> : null}
              {column.orders.map((order) => (
                <OrderCard
                  key={order.id}
                  order={order}
                  t={t}
                  locale={locale}
                  busy={movingId === order.id}
                  onPrint={() => setPrinting(order)}
                  onMove={async (status) => {
                    if (status === "cancelled" && !(await confirm({ title: t.cancel, message: fill(t.cancelConfirm, order.display_number), variant: "danger" }))) return;
                    await act(order, () => setOrderStatus(slug, order.id, status));
                  }}
                  canBlock={canBlock}
                  onBlock={async () => {
                    if (!(await confirm({ title: t.block, message: t.blockConfirm, variant: "danger" }))) return;
                    await act(order, () => blockOrderSender(slug, order.id));
                  }}
                />
              ))}
            </div>
          </section>
        ))}
      </div>
      {printing ? <OrderTicket order={printing} t={t} rtl={rtl} onDone={donePrinting} /> : null}
    </div>
  );
}
