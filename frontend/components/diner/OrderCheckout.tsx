"use client";

import { useRef, useState } from "react";

import Turnstile, { TURNSTILE_SITE_KEY } from "@/components/start/Turnstile";
import type { CartLine } from "@/lib/cart";
import type { DinerChannel } from "@/lib/ordering";
import {
  deviceId,
  humanPass,
  keepHumanPass,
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
  captcha_required: "orderErrorVerify",
  verification_failed: "orderErrorVerify",
  bad_table: "orderErrorTable",
};

type Props = {
  slug: string;
  menuId: string;
  channel: DinerChannel;
  tableNumber: number | null;
  lines: CartLine[];
  currency: string;
  locale: Locale;
  /** What the diner will pay, including any added tax. */
  total: number;
  onPlaced: (order: PlacedOrder) => void;
};

export default function OrderCheckout({
  slug, menuId, channel, tableNumber, lines, currency, locale, total, onPlaced,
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

  // Checked once a day per browser; the server's pass stands in for it afterwards.
  const [pass, setPass] = useState(() => humanPass(slug));
  // A table order is asked only when the server says unusually many orders are arriving.
  const [askCaptcha, setAskCaptcha] = useState(false);
  const needsCaptcha = (askCaptcha || (channel !== "table" && !pass)) && Boolean(TURNSTILE_SITE_KEY);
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
        ...(pass ? { human_pass: pass } : {}),
      });
      attempt.current = null;
      if (placed.human_pass) keepHumanPass(slug, placed.human_pass);
      onPlaced(placed);
    } catch (e) {
      const code = e instanceof OrderRequestError ? e.code : "failed";
      setError(getUiMessage(ERROR_KEYS[code] ?? "orderErrorGeneric", locale));
      setCaptchaReset((n) => n + 1);
      if (code === "captcha_required") {
        setAskCaptcha(true);
        setCaptcha(null);
      }
      if (code === "captcha_required" || code === "verification_failed") {
        keepHumanPass(slug, null);
        setPass(null);
      }
    } finally {
      setIsSending(false);
    }
  }

  const inputClass =
    "w-full rounded-xl border border-zinc-200 px-3 py-2 text-base text-zinc-900 outline-none focus:border-zinc-900";

  // No wrapper box: the send button has to stick to the bottom of the cart's scroll area.
  return (
    <div className="contents [&>*]:mt-2">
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
      {needsCaptcha ? <Turnstile action="order" appearance="interaction-only" onToken={setCaptcha} resetKey={captchaReset} /> : null}
      {error ? <p role="alert" className="text-sm font-medium text-red-600">{error}</p> : null}
      <div className="sticky bottom-0 bg-white pt-1">
      <button
        type="button"
        onClick={() => void send()}
        disabled={isSending || (needsCaptcha && !captcha)}
        className="flex w-full items-center justify-center gap-2 rounded-2xl bg-zinc-900 px-4 py-3 text-base font-semibold text-white active:scale-[0.995] disabled:bg-zinc-300"
      >
        <span>{getUiMessage(isSending ? "sendingOrder" : "sendOrder", locale)}</span>
        <span className="tabular-nums opacity-90">{formatCurrency(total, currency, locale)}</span>
      </button>
      <p className="mt-1 text-center text-xs text-zinc-500">{getUiMessage("payAtPlace", locale)}</p>
      </div>
    </div>
  );
}
