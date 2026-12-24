"use client";

import { useState } from "react";

import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import { fetchBlocks, unblockAllSenders, unblockSender, type OrderBlock } from "@/lib/ownerOrdersApi";
import type { Locale } from "@/types/menu";

/** Folded list of blocked phones; loaded when opened. */
export default function BlockedSenders({ slug, t, locale }: { slug: string; t: OrdersMessages; locale: Locale }) {
  const [blocks, setBlocks] = useState<OrderBlock[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = (change: () => Promise<unknown>) =>
    change()
      .then(() => fetchBlocks(slug))
      .then((r) => {
        setBlocks(r.blocks);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));

  const describe = (block: OrderBlock) => {
    const order = block.order;
    if (!order) return t.unknownSender;
    return [
      order.guest_label,
      order.customer_phone,
      order.table_number ? fill(t.table, order.table_number) : null,
      `#${order.display_number}`,
    ].filter(Boolean).join(" · ");
  };

  return (
    <details
      className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm"
      onToggle={(e) => {
        if (e.currentTarget.open) void run(async () => {});
      }}
    >
      <summary className="cursor-pointer text-base font-semibold text-zinc-900">{t.blocksShow}</summary>
      {error ? <p role="alert" className="mt-2 text-sm text-red-600">{error}</p> : null}
      {blocks?.length === 0 ? <p className="mt-2 text-sm text-zinc-500">{t.blocksNone}</p> : null}
      <ul className="mt-2 divide-y divide-zinc-100">
        {blocks?.map((block) => (
          <li key={block.id} className="flex min-h-[44px] items-center justify-between gap-3 py-2 text-sm text-zinc-900">
            <span>
              {describe(block)}
              <span className="block text-xs text-zinc-500">
                {new Date(block.created_at).toLocaleString(locale === "he" ? "he-IL" : "en-GB")}
              </span>
            </span>
            <button type="button" className="shrink-0 font-semibold underline" onClick={() => void run(() => unblockSender(slug, block.id))}>
              {t.unblockOne}
            </button>
          </li>
        ))}
      </ul>
      {blocks?.length ? (
        <button type="button" className="mt-2 text-sm text-zinc-500 underline" onClick={() => void run(() => unblockAllSenders(slug))}>
          {t.unblock}
        </button>
      ) : null}
    </details>
  );
}
