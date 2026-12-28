"use client";

import { tableNumbers, tableState, type TableState } from "@/lib/floor";
import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import type { Floor } from "@/lib/ownerOrdersApi";

const LOOK: Record<TableState, string> = {
  call: "border-2 border-red-500 bg-red-50 text-red-900",
  new: "border-2 border-amber-500 bg-amber-50 text-amber-900",
  ready: "border-2 border-emerald-500 bg-emerald-50 text-emerald-900",
  open: "border-zinc-400 bg-zinc-200 text-zinc-900",
  free: "border-zinc-200 bg-white text-zinc-400",
};

export default function TableMap({
  floor, count, t, onOpen,
}: {
  floor: Floor;
  count: number | null;
  t: OrdersMessages;
  onOpen: (table: number) => void;
}) {
  const words: Record<TableState, string> = {
    call: t.stateCall, new: t.stateNew, ready: t.stateReady, open: t.stateOpen, free: t.stateFree,
  };
  const numbers = tableNumbers(floor, count);
  if (!numbers.length) return <p className="text-sm text-zinc-500">{t.noTables}</p>;
  return (
    <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 lg:grid-cols-6">
      {numbers.map((table) => {
        const state = tableState(floor, table);
        return (
          <button
            key={table}
            type="button"
            onClick={() => onOpen(table)}
            aria-label={`${fill(t.table, table)}, ${words[state]}`}
            className={`flex min-h-[88px] flex-col items-center justify-center rounded-2xl border p-2 ${LOOK[state]}`}
          >
            <span className="text-2xl font-bold">{table}</span>
            <span className="text-xs font-semibold">{words[state]}</span>
          </button>
        );
      })}
    </div>
  );
}
