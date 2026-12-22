"use client";

import { useEffect } from "react";
import { createPortal } from "react-dom";

import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import type { RestaurantOrder } from "@/lib/ownerOrdersApi";
import "./orders-print.css";

export function orderOrigin(order: RestaurantOrder, t: OrdersMessages): string {
  const where = order.table_number
    ? fill(t.table, order.table_number)
    : order.source === "waiter"
      ? t.waiter
      : t.general;
  return order.guest_label ? `${order.table_number ? `${where} · ` : ""}${order.guest_label}` : where;
}

/** Renders the ticket, opens the print dialog, and reports when it is closed. */
export default function OrderTicket({
  order, t, rtl, onDone,
}: {
  order: RestaurantOrder;
  t: OrdersMessages;
  rtl: boolean;
  onDone: () => void;
}) {
  useEffect(() => {
    window.addEventListener("afterprint", onDone, { once: true });
    const timer = window.setTimeout(() => window.print(), 50);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("afterprint", onDone);
    };
  }, [order.id, onDone]);

  return createPortal(
    <div className="order-ticket" dir={rtl ? "rtl" : "ltr"}>
      <p style={{ fontSize: 26, fontWeight: 700 }}>#{order.display_number}</p>
      <p style={{ fontSize: 18, fontWeight: 700 }}>{orderOrigin(order, t)}</p>
      <p>{new Date(order.created_at).toLocaleString(rtl ? "he-IL" : "en-GB")}</p>
      <hr />
      {order.lines.map((line) => (
        <div key={line.id} style={{ margin: "6px 0" }}>
          <p style={{ fontSize: 16, fontWeight: 700 }}>
            {line.quantity} × {line.name_snapshot}
            {line.variant_name ? ` (${line.variant_name})` : ""}
          </p>
          {line.modifier_snapshot?.map((m, i) => <p key={i}>+ {m.name}</p>)}
          {line.notes ? <p>* {line.notes}</p> : null}
        </div>
      ))}
      {order.notes ? (
        <>
          <hr />
          <p style={{ fontWeight: 700 }}>{t.notes}: {order.notes}</p>
        </>
      ) : null}
    </div>,
    document.body,
  );
}
