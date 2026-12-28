"use client";

import { Bell, Receipt } from "lucide-react";
import { useEffect, useState } from "react";

import { callStaff, OrderRequestError } from "@/lib/ordersApi";
import { getUiMessage } from "@/utils/i18n";
import type { Locale } from "@/types/menu";

type Kind = "waiter" | "bill";

/** "Call a waiter" / "Bill please" for a diner sitting at a table. */
export default function CallStaffBar({ slug, tableNumber, locale }: { slug: string; tableNumber: number; locale: Locale }) {
  const [sent, setSent] = useState<"sent" | "already" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // The answer to a press goes away on its own.
  useEffect(() => {
    if (!sent && !error) return;
    const timer = window.setTimeout(() => {
      setSent(null);
      setError(null);
    }, 5000);
    return () => window.clearTimeout(timer);
  }, [sent, error]);

  async function send(kind: Kind) {
    setBusy(true);
    setError(null);
    setSent(null);
    try {
      setSent(await callStaff(slug, tableNumber, kind));
    } catch (e) {
      const code = e instanceof OrderRequestError ? e.code : "failed";
      setError(getUiMessage(code === "cooldown" ? "callCooldown" : "callError", locale));
    } finally {
      setBusy(false);
    }
  }

  const button =
    "flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-2xl border border-zinc-200 bg-white text-sm font-semibold text-zinc-900 active:scale-[0.99] disabled:opacity-50";

  return (
    <div className="mx-3 mt-3">
      <div className="flex gap-2">
        <button type="button" disabled={busy} onClick={() => void send("waiter")} className={button}>
          <Bell className="h-4 w-4" aria-hidden />
          {getUiMessage("callWaiter", locale)}
        </button>
        <button type="button" disabled={busy} onClick={() => void send("bill")} className={button}>
          <Receipt className="h-4 w-4" aria-hidden />
          {getUiMessage("askBill", locale)}
        </button>
      </div>
      {sent ? <p role="status" className="mt-1 text-center text-sm text-emerald-700">{getUiMessage(sent === "already" ? "callAlready" : "callSent", locale)}</p> : null}
      {error ? <p role="alert" className="mt-1 text-center text-sm text-red-600">{error}</p> : null}
    </div>
  );
}
