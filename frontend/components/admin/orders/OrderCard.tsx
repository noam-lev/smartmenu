"use client";

import { Printer } from "lucide-react";

import { orderOrigin } from "./OrderTicket";
import type { OrdersMessages } from "@/lib/ordersI18n";
import type { RestaurantOrder } from "@/lib/ownerOrdersApi";
import type { OrderStatusValue } from "@/lib/ordersApi";
import { formatCurrency } from "@/utils/currency";
import type { Locale } from "@/types/menu";

type Props = {
  order: RestaurantOrder;
  t: OrdersMessages;
  locale: Locale;
  busy: boolean;
  canBlock?: boolean;
  canCancel?: boolean;
  /** Given when the food is waiting to be taken to the table. */
  onServe?: () => void;
  onMove: (status: Exclude<OrderStatusValue, "new">) => void;
  onBlock: () => void;
  onPrint: () => void;
};

export default function OrderCard({ order, t, locale, busy, canBlock = true, canCancel = true, onServe, onMove, onBlock, onPrint }: Props) {
  const open = order.status === "new" || order.status === "in_progress";
  const created = new Date(order.created_at);
  const language = locale === "he" ? "he-IL" : "en-GB";
  const clock = created.toLocaleTimeString(language, { hour: "2-digit", minute: "2-digit" });
  // An order left over from another day must not look like it just arrived.
  const time = created.toDateString() === new Date().toDateString()
    ? clock
    : `${created.toLocaleDateString(language, { day: "numeric", month: "numeric" })} ${clock}`;
  const button = "min-h-[44px] rounded-xl px-3 text-sm font-semibold disabled:opacity-50";

  return (
    <article
      className={`rounded-2xl border bg-white p-3 shadow-sm ${
        order.status === "new" ? "border-amber-400 ring-2 ring-amber-100" : "border-zinc-200"
      } ${order.status === "cancelled" ? "opacity-60" : ""}`}
    >
      <header className="flex items-baseline justify-between gap-2">
        <h3 className="text-xl font-bold text-zinc-900">#{order.display_number}</h3>
        <span className="text-sm text-zinc-500">{time}</span>
      </header>
      <p className="text-base font-semibold text-zinc-900">{orderOrigin(order, t)}</p>
      {order.customer_phone ? (
        <a href={`tel:${order.customer_phone}`} className="text-sm text-zinc-600 underline" dir="ltr">
          {order.customer_phone}
        </a>
      ) : null}
      <ul className="my-2 space-y-1.5 border-y border-zinc-100 py-2">
        {order.lines.map((line) => (
          <li key={line.id}>
            <p className="text-sm font-semibold text-zinc-900">
              {line.quantity} × {line.name_snapshot}
              {line.variant_name ? ` (${line.variant_name})` : ""}
            </p>
            {line.modifier_snapshot?.length ? (
              <p className="text-xs text-zinc-600">{line.modifier_snapshot.map((m) => m.name).join(", ")}</p>
            ) : null}
            {line.notes ? <p className="text-xs font-medium text-amber-700">{line.notes}</p> : null}
          </li>
        ))}
      </ul>
      {order.notes ? (
        <p className="mb-2 rounded-lg bg-amber-50 p-2 text-sm text-amber-900">{order.notes}</p>
      ) : null}
      <p className="mb-2 flex justify-between text-sm text-zinc-900">
        <span>{t.total}</span>
        <span className="font-bold tabular-nums">{formatCurrency(order.total, order.currency, locale)}</span>
      </p>
      <div className="flex flex-wrap gap-2">
        {order.status === "new" ? (
          <button type="button" disabled={busy} onClick={() => onMove("in_progress")} className={`${button} flex-1 bg-zinc-900 text-white`}>
            {t.accept}
          </button>
        ) : null}
        {order.status === "in_progress" ? (
          <button type="button" disabled={busy} onClick={() => onMove("completed")} className={`${button} flex-1 bg-emerald-600 text-white`}>
            {t.complete}
          </button>
        ) : null}
        {onServe ? (
          <button type="button" disabled={busy} onClick={onServe} className={`${button} flex-1 bg-emerald-600 text-white`}>
            {t.markServed}
          </button>
        ) : null}
        {order.status === "completed" ? (
          <button type="button" disabled={busy} onClick={() => onMove("in_progress")} className={`${button} border border-zinc-200`}>
            {t.reopen}
          </button>
        ) : null}
        <button type="button" onClick={onPrint} aria-label={t.print} title={t.print} className={`${button} border border-zinc-200 text-zinc-700`}>
          <Printer className="h-4 w-4" aria-hidden />
        </button>
        {open && canCancel ? (
          <button type="button" disabled={busy} onClick={() => onMove("cancelled")} className={`${button} text-red-600`}>
            {t.cancel}
          </button>
        ) : null}
        {canBlock && order.status === "new" && order.source !== "waiter" ? (
          <button type="button" disabled={busy} onClick={onBlock} className={`${button} text-zinc-500`}>
            {t.block}
          </button>
        ) : null}
      </div>
    </article>
  );
}
