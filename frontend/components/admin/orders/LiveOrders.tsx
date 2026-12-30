"use client";

import { useCallback, useState } from "react";
import { Volume2, VolumeX } from "lucide-react";

import BlockDialog from "./BlockDialog";
import OrderCard from "./OrderCard";
import OrderTicket from "./OrderTicket";
import { useLiveOrders } from "./useLiveOrders";
import { useDialogs } from "@/context/DialogProvider";
import { isReady } from "@/lib/floor";
import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import { blockOrderSender, markCallHandled, markServed, setOrderStatus, type RestaurantOrder } from "@/lib/ownerOrdersApi";
import type { Locale } from "@/types/menu";

type Props = { slug: string; t: OrdersMessages; locale: Locale; rtl: boolean; /** The waiter's list: no blocking, and a column of food to serve. */
  waiter?: boolean };

export default function LiveOrders({ slug, t, locale, rtl, waiter = false }: Props) {
  const { snapshot, error, stale, sound, soundBlocked, toggleSound, refresh } = useLiveOrders(slug);
  const { confirm } = useDialogs();
  const [movingId, setMovingId] = useState<string | null>(null);
  const [blocking, setBlocking] = useState<RestaurantOrder | null>(null);
  const [printing, setPrinting] = useState<RestaurantOrder | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [handlingId, setHandlingId] = useState<string | null>(null);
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

  const ready = waiter ? (snapshot?.orders.filter(isReady) ?? []) : [];
  // In the order an order moves through them.
  const columns = [
    { title: t.columnNew, orders: snapshot?.orders.filter((o) => o.status === "new") ?? [] },
    { title: t.columnInProgress, orders: snapshot?.orders.filter((o) => o.status === "in_progress") ?? [] },
    ...(waiter ? [{ title: t.stateReady, orders: ready }] : []),
  ];
  // Finished orders stay out of the way until someone asks for them.
  const done = (snapshot?.orders.filter((o) => (o.status === "completed" || o.status === "cancelled") && !ready.includes(o)) ?? []).reverse();

  const card = (order: RestaurantOrder) => (
    <OrderCard
      key={order.id}
      order={order}
      t={t}
      locale={locale}
      busy={movingId === order.id}
      canBlock={!waiter}
      canCancel={!waiter || order.status === "new"}
      onServe={waiter && isReady(order) ? () => void act(order, () => markServed(slug, order.id)) : undefined}
      onPrint={() => setPrinting(order)}
      onMove={async (status) => {
        if (status === "cancelled" && !(await confirm({ title: t.cancel, message: fill(t.cancelConfirm, order.display_number), variant: "danger" }))) return;
        await act(order, () => setOrderStatus(slug, order.id, status));
      }}
      onBlock={() => setBlocking(order)}
    />
  );

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className={`flex items-center gap-2 text-sm ${stale ? "font-semibold text-red-600" : "text-zinc-500"}`} role="status">
          <span className={`h-2.5 w-2.5 rounded-full ${stale ? "bg-red-600" : "bg-emerald-500"}`} />
          {stale ? t.disconnected : t.connected}
          <span className="text-zinc-400">· {t.dayHint}</span>
        </p>
        <button
          type="button"
          onClick={toggleSound}
          aria-pressed={sound}
          className={`inline-flex min-h-[44px] items-center gap-2 rounded-xl border px-3 text-sm font-semibold ${
            sound && !soundBlocked ? "border-zinc-200 text-zinc-600" : "border-amber-400 bg-amber-50 text-amber-900"
          }`}
        >
          {sound && !soundBlocked ? <Volume2 className="h-4 w-4" aria-hidden /> : <VolumeX className="h-4 w-4" aria-hidden />}
          {soundBlocked ? t.soundBlocked : sound ? t.soundOn : t.soundOff}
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
                disabled={handlingId === c.id}
                className="min-h-[40px] rounded-xl bg-zinc-900 px-3 text-sm font-semibold text-white disabled:bg-zinc-300"
                onClick={() => {
                  setHandlingId(c.id);
                  setActionError(null);
                  void markCallHandled(slug, c.id).catch((e: Error) => setActionError(e.message)).then(refresh).finally(() => setHandlingId(null));
                }}
              >
                {t.handled}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <div className={`grid gap-4 ${waiter ? "md:grid-cols-3" : "md:grid-cols-2"}`}>
        {columns.map((column, index) => (
          <section key={column.title} aria-label={column.title}>
            <h2 className="mb-2 text-sm font-bold text-zinc-700">
              {column.title} <span className="text-zinc-400">({column.orders.length})</span>
            </h2>
            <div className="space-y-3">
              {column.orders.length === 0 && index === 0 ? <p className="text-sm text-zinc-400">{t.none}</p> : null}
              {column.orders.map(card)}
            </div>
          </section>
        ))}
      </div>
      {done.length ? (
        <details className="mt-6">
          <summary className="min-h-[44px] cursor-pointer text-sm font-bold text-zinc-700">
            {t.columnDone} <span className="text-zinc-400">({done.length})</span>
          </summary>
          <div className="mt-2 grid gap-3 md:grid-cols-3">{done.map(card)}</div>
        </details>
      ) : null}
      {blocking ? (
        <BlockDialog
          t={t}
          onClose={() => setBlocking(null)}
          onChoose={(deleteOrders) => {
            const order = blocking;
            setBlocking(null);
            void act(order, () => blockOrderSender(slug, order.id, deleteOrders));
          }}
        />
      ) : null}
      {printing ? <OrderTicket order={printing} t={t} rtl={rtl} onDone={donePrinting} /> : null}
    </div>
  );
}
