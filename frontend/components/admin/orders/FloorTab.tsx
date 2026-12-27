"use client";

import TableMap from "./TableMap";
import TableView from "./TableView";
import { useFloor } from "./useFloor";
import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import type { Locale } from "@/types/menu";

type Props = {
  onOpenOrders: () => void;
  slug: string;
  t: OrdersMessages;
  locale: Locale;
  rtl: boolean;
  count: number | null;
  canOrder: boolean;
  table: number | null;
  onSelect: (table: number | null) => void;
  onAddOrder: () => void;
};

export default function FloorTab({ slug, t, locale, rtl, count, canOrder, table, onSelect, onAddOrder, onOpenOrders }: Props) {
  const { floor, error, stale, refresh } = useFloor(slug);

  return (
    <div>
      {stale ? <p role="status" className="mb-3 rounded-xl bg-red-50 p-3 text-sm font-semibold text-red-700">{t.disconnected}</p> : null}
      {error ? <p role="alert" className="mb-3 text-sm text-red-600">{error}</p> : null}
      {floor?.unseated?.length && table === null ? (
        <button type="button" onClick={onOpenOrders} className="mb-3 min-h-[44px] w-full rounded-xl border-2 border-amber-500 bg-amber-50 p-3 text-sm font-semibold text-amber-900">
          {fill(t.unseated, floor.unseated.length)}
        </button>
      ) : null}
      {!floor ? null : table === null ? (
        <TableMap floor={floor} count={count} t={t} onOpen={onSelect} />
      ) : (
        <TableView slug={slug} table={table} floor={floor} t={t} locale={locale} rtl={rtl} canOrder={canOrder}
          refresh={refresh} onBack={() => onSelect(null)} onAddOrder={onAddOrder} />
      )}
    </div>
  );
}
