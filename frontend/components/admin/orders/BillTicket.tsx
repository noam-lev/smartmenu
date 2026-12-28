"use client";

import { createPortal } from "react-dom";

import type { BillRow } from "@/lib/floor";
import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import { formatCurrency } from "@/utils/currency";
import type { Locale } from "@/types/menu";
import { usePrintTicket } from "./usePrintTicket";
import "./orders-print.css";

/** The table's bill on the receipt printer. It says it is not a tax invoice. */
export default function BillTicket({
  table, rows, total, tax, currency, t, locale, rtl, onDone,
}: {
  table: number;
  rows: BillRow[];
  total: number;
  tax: number;
  currency: string;
  t: OrdersMessages;
  locale: Locale;
  rtl: boolean;
  onDone: () => void;
}) {
  const ref = usePrintTicket(onDone);

  const money = (value: number) => formatCurrency(value, currency, locale);

  return createPortal(
    <div ref={ref} className="order-ticket" dir={rtl ? "rtl" : "ltr"}>
      <p className="order-ticket-where">{fill(t.table, table)}</p>
      <hr />
      {rows.map((row) => (
        <div key={row.key} className="order-ticket-line">
          <p className="order-ticket-meta">
            <span>{row.quantity} × {row.name}</span>
            <span>{money(row.total)}</span>
          </p>
          {row.extras ? <p className="order-ticket-extra">{row.extras}</p> : null}
        </div>
      ))}
      <hr />
      {tax ? <p className="order-ticket-meta"><span>{t.taxWord}</span><span>{money(tax)}</span></p> : null}
      <p className="order-ticket-meta"><span>{t.total}</span><span>{money(total)}</span></p>
      <p className="order-ticket-count">{t.notInvoice}</p>
    </div>,
    document.body,
  );
}
