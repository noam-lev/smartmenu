"use client";

import type { OrdersMessages } from "@/lib/ordersI18n";

type Props = {
  t: OrdersMessages;
  onChoose: (deleteOrders: boolean) => void;
  onClose: () => void;
};

/** Block the sender, with or without erasing what they sent. */
export default function BlockDialog({ t, onChoose, onClose }: Props) {
  const button = "min-h-[48px] w-full rounded-xl px-4 text-sm font-semibold";
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-4 sm:items-center" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={t.block}
        className="w-full max-w-sm space-y-2 rounded-2xl bg-white p-4 shadow-xl"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => e.key === "Escape" && onClose()}
      >
        <h2 className="text-base font-bold text-zinc-900">{t.block}</h2>
        <p className="text-sm text-zinc-700">{t.blockConfirm}</p>
        <button type="button" autoFocus onClick={() => onChoose(false)} className={`${button} bg-zinc-900 text-white`}>
          {t.blockOnly}
        </button>
        <button type="button" onClick={() => onChoose(true)} className={`${button} bg-red-600 text-white`}>
          {t.blockAndDelete}
        </button>
        <p className="text-xs text-zinc-500">{t.blockDeleteHint}</p>
        <button type="button" onClick={onClose} className={`${button} text-zinc-600`}>
          {t.keep}
        </button>
      </div>
    </div>
  );
}
