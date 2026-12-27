"use client";

import { useRef, useState } from "react";

import type { CartLine } from "@/lib/cart";
import { ordersMessages } from "@/lib/ordersI18n";
import { newUuid, toRequestLines } from "@/lib/ordersApi";
import { createStaffOrder } from "@/lib/ownerOrdersApi";
import { waiterPath } from "@/lib/staffMode";
import { tenantHref } from "@/lib/tenantLocale";
import { formatCurrency } from "@/utils/currency";
import type { Locale } from "@/types/menu";

type Props = {
  slug: string;
  lines: CartLine[];
  currency: string;
  locale: Locale;
  total: number;
  initialTable: number | null;
  /** Null when the restaurant has no tables. */
  tables: { count: number | null } | null;
  onSent: () => void;
};

/** The waiter's end of the cart: which table, and straight to the kitchen. */
export default function StaffCheckout({ slug, lines, currency, locale, total, initialTable, tables, onSent }: Props) {
  const t = ordersMessages(locale);
  const [table, setTable] = useState(initialTable ? String(initialTable) : "");
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const attempt = useRef<{ content: string; key: string } | null>(null);

  async function send() {
    if (sending) return;
    const number = tables && table ? Number(table) : null;
    const request = {
      lines: toRequestLines(lines),
      ...(number ? { table_number: number } : {}),
      name: name.trim(),
      notes: notes.trim(),
    };
    const content = JSON.stringify(request);
    if (attempt.current?.content !== content) attempt.current = { content, key: newUuid() };
    setSending(true);
    setError(null);
    try {
      const placed = await createStaffOrder(slug, { ...request, idempotency_key: attempt.current.key });
      onSent();
      window.location.assign(tenantHref(waiterPath(slug, number, placed.display_number), locale));
    } catch (e) {
      setError((e as Error).message);
      setSending(false);
    }
  }

  const input = "w-full rounded-xl border border-zinc-200 px-3 py-2 text-base text-zinc-900";

  return (
    <div className="contents [&>*]:mt-2">
      {tables ? (
        <input type="number" min={1} max={tables.count ?? 9999} inputMode="numeric" className={input}
          placeholder={t.tableField} aria-label={t.tableField} value={table} onChange={(e) => setTable(e.target.value)} />
      ) : null}
      <input className={input} maxLength={40} placeholder={t.nameField} aria-label={t.nameField} value={name} onChange={(e) => setName(e.target.value)} />
      <input className={input} maxLength={300} placeholder={t.notes} aria-label={t.notes} value={notes} onChange={(e) => setNotes(e.target.value)} />
      {error ? <p role="alert" className="text-sm font-medium text-red-600">{error}</p> : null}
      <div className="sticky bottom-0 bg-white pt-1">
        <button type="button" onClick={() => void send()} disabled={sending}
          className="flex w-full items-center justify-center gap-2 rounded-2xl bg-zinc-900 px-4 py-3 text-base font-semibold text-white disabled:bg-zinc-300">
          <span>{t.sendKitchen}</span>
          <span className="tabular-nums opacity-90">{formatCurrency(total, currency, locale)}</span>
        </button>
      </div>
    </div>
  );
}
