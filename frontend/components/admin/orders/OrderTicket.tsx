"use client";

import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";

import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import { itemCount, modifierLine } from "@/lib/ticket";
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
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // A receipt is as long as its content. CSS has no "80mm by auto" page, so measure the ticket.
    const page = document.createElement("style");
    const height = Math.ceil(((ref.current?.offsetHeight ?? 0) * 25.4) / 96) + 6;
    page.textContent = `@page { size: 80mm ${Math.max(height, 90)}mm; margin: 0; }`;
    document.head.appendChild(page);
    window.addEventListener("afterprint", onDone, { once: true });
    const timer = window.setTimeout(() => window.print(), 50);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("afterprint", onDone);
      page.remove();
    };
  }, [order.id, onDone]);

  const at = new Date(order.created_at);
  const locale = rtl ? "he-IL" : "en-GB";
  const time = `${at.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" })} · ${at.toLocaleDateString(locale, { day: "2-digit", month: "2-digit" })}`;

  return createPortal(
    <div ref={ref} className="order-ticket" dir={rtl ? "rtl" : "ltr"}>
      <p className="order-ticket-where">
        {order.table_number ? fill(t.table, order.table_number) : order.source === "named" ? t.pickup : order.source === "waiter" ? t.waiter : t.general}
      </p>
      {order.guest_label ? <p className="order-ticket-name">{order.guest_label}</p> : null}
      <p className="order-ticket-meta">
        <span>#{order.display_number}</span>
        <span>{time}</span>
      </p>
      <hr />
      {order.lines.map((line) => (
        <div key={line.id} className="order-ticket-line">
          <p className="order-ticket-item">
            {line.quantity} × {line.name_snapshot}
            {line.variant_name ? ` (${line.variant_name})` : ""}
          </p>
          {line.modifier_snapshot?.map((m, i) => (
            <p key={i} className="order-ticket-extra">{modifierLine(m.name ?? "")}</p>
          ))}
          {line.notes ? <p className="order-ticket-note">{line.notes}</p> : null}
        </div>
      ))}
      {order.notes ? <p className="order-ticket-note">{t.notes}: {order.notes}</p> : null}
      <hr />
      <p className="order-ticket-count">{fill(t.itemCount, itemCount(order.lines))}</p>
    </div>,
    document.body,
  );
}
