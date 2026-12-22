"use client";

import { useRef, useState } from "react";

import Turnstile, { TURNSTILE_SITE_KEY } from "@/components/start/Turnstile";
import type { CartLine } from "@/lib/cart";
import type { DinerChannel } from "@/lib/ordering";
import {
  deviceId,
  newUuid,
  OrderRequestError,
  placeOrder,
  toRequestLines,
  type PlacedOrder,
} from "@/lib/ordersApi";
import { formatCurrency } from "@/utils/currency";
import { getUiMessage, getUiTemplate, type UiMessageKey } from "@/utils/i18n";
import type { Locale } from "@/types/menu";

const ERROR_KEYS: Record<string, UiMessageKey> = {
  network: "orderErrorNetwork",
  name_required: "orderErrorName",
  restaurant_busy: "orderErrorBusy",
  table_busy: "orderErrorTooMany",
  too_many_orders: "orderErrorTooMany",
  blocked: "orderErrorOff",
  ordering_off: "orderErrorOff",
  item_unavailable: "orderErrorItem",
  invalid_options: "orderErrorItem",
  menu_closed: "orderErrorClosed",
  verification_failed: "orderErrorVerify",
  bad_table: "orderErrorTable",
};

type Props = {
  slug: string;
  menuId: string;
  channel: DinerChannel;
  tableNumber: number | null;
  lines: CartLine[];
  subtotal: number;
  currency: string;
  locale: Locale;
  tax?: { mode?: string; rate?: number; label?: string } | null;
  onPlaced: (order: PlacedOrder) => void;
};

export default function OrderCheckout({
  slug, menuId, channel, tableNumber, lines, subtotal, currency, locale, tax, onPlaced,
}: Props) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSending, setIsSending] = useState(false);
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [captchaReset, setCaptchaReset] = useState(0);
  // The same attempt keeps its key, so a retry after a lost reply cannot order twice.
  const attempt = useRef<{ content: string; key: string } | null>(null);

  const needsCaptcha = channel !== "table" && Boolean(TURNSTILE_SITE_KEY);
  const taxRate = tax?.rate && (tax.mode === "inclusive" || tax.mode === "exclusive") ? tax.rate : 0;
  const total = tax?.mode === "exclusive" ? subtotal * (1 + taxRate / 100) : subtotal;

  async function send() {
    if (isSending) return;
    if (channel === "named" && !name.trim()) {
      setError(getUiMessage("orderErrorName", locale));
      return;
    }
    setIsSending(true);
    setError(null);
    const request = {
      channel,
      lines: toRequestLines(lines),
      menu_id: menuId,
      ...(channel === "table" && tableNumber ? { table_number: tableNumber } : {}),
      name: name.trim(),
      phone: phone.trim(),
      notes: notes.trim(),
    };
    const content = JSON.stringify(request);
    if (attempt.current?.content !== content) attempt.current = { content, key: newUuid() };
    try {
      const placed = await placeOrder(slug, {
        ...request,
        idempotency_key: attempt.current.key,
        device_id: deviceId(),
        ...(captcha ? { turnstile_token: captcha } : {}),
      });
      attempt.current = null;
      onPlaced(placed);
    } catch (e) {
      const code = e instanceof OrderRequestError ? e.code : "failed";
      setError(getUiMessage(ERROR_KEYS[code] ?? "orderErrorGeneric", locale));
      setCaptchaReset((n) => n + 1);
    } finally {
      setIsSending(false);
    }
  }

  const inputClass =
    "w-full rounded-xl border border-zinc-200 px-3 py-2 text-base text-zinc-900 outline-none focus:border-zinc-900";

  return (
    <div className="mt-3 space-y-2">
      {channel === "table" && tableNumber ? (
        <p className="text-sm font-semibold text-zinc-900">
          {getUiTemplate("tableLabel", locale, { n: String(tableNumber) })}
        </p>
      ) : null}
      {channel === "named" ? (
        <div className="grid grid-cols-2 gap-2">
          <input className={inputClass} maxLength={40} autoComplete="given-name"
            placeholder={getUiMessage("yourName", locale)} aria-label={getUiMessage("yourName", locale)}
            value={name} onChange={(e) => setName(e.target.value)} />
          <input className={inputClass} maxLength={30} inputMode="tel" autoComplete="tel"
            placeholder={getUiMessage("yourPhone", locale)} aria-label={getUiMessage("yourPhone", locale)}
            value={phone} onChange={(e) => setPhone(e.target.value)} />
        </div>
      ) : null}
      <input className={inputClass} maxLength={300}
        placeholder={getUiMessage("orderNotes", locale)} aria-label={getUiMessage("orderNotes", locale)}
        value={notes} onChange={(e) => setNotes(e.target.value)} />
      {taxRate ? (
        <p className="text-xs text-zinc-500">
          {getUiTemplate(tax?.mode === "exclusive" ? "taxAdded" : "taxIncluded", locale, {
            label: tax?.label ?? "",
            rate: String(taxRate),
          })}
        </p>
      ) : null}
      {needsCaptcha ? <Turnstile action="order" onToken={setCaptcha} resetKey={captchaReset} /> : null}
      {error ? <p role="alert" className="text-sm font-medium text-red-600">{error}</p> : null}
      <button
        type="button"
        onClick={() => void send()}
        disabled={isSending || (needsCaptcha && !captcha)}
        className="flex w-full items-center justify-center gap-2 rounded-2xl bg-zinc-900 px-4 py-3 text-base font-semibold text-white active:scale-[0.995] disabled:bg-zinc-300"
      >
        <span>{getUiMessage(isSending ? "sendingOrder" : "sendOrder", locale)}</span>
        <span className="tabular-nums opacity-90">{formatCurrency(total, currency, locale)}</span>
      </button>
      <p className="text-center text-xs text-zinc-500">{getUiMessage("payAtPlace", locale)}</p>
    </div>
  );
}
