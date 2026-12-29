"use client";

import { useEffect, useState } from "react";

import { fetchOrderStatus, type OrderStatusInfo } from "@/lib/ordersApi";
import { getUiMessage, getUiTemplate, type UiMessageKey } from "@/utils/i18n";
import type { Locale } from "@/types/menu";

const POLL_MS = 6000;
const STATUS_KEYS: Record<OrderStatusInfo["status"], UiMessageKey> = {
  new: "orderStatusNew",
  in_progress: "orderStatusInProgress",
  completed: "orderStatusCompleted",
  cancelled: "orderStatusCancelled",
};

/** The diner's last order, followed until it is done or dismissed. */
export default function OrderStatusBanner({
  token, locale, onClose,
}: {
  token: string;
  locale: Locale;
  onClose: (token: string) => void;
}) {
  const [order, setOrder] = useState<OrderStatusInfo | null>(null);
  const done = order?.status === "completed" || order?.status === "cancelled";

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;
    const poll = async () => {
      window.clearTimeout(timer);
      if (document.visibilityState === "visible") {
        const result = await fetchOrderStatus(token);
        if (stopped) return;
        if (result === "gone") return onClose(token);
        if (result) {
          setOrder(result);
          if (result.status === "completed" || result.status === "cancelled") return;
        }
      }
      timer = window.setTimeout(() => void poll(), POLL_MS);
    };
    const onVisible = () => {
      if (document.visibilityState === "visible") void poll();
    };
    void poll();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [token, onClose]);

  if (!order) return null;

  return (
    <div
      role="status"
      className={`mx-3 mt-3 flex items-center justify-between gap-3 rounded-2xl p-3 ${
        order.status === "cancelled" ? "bg-red-50 text-red-900" : "bg-emerald-50 text-emerald-900"
      }`}
    >
      <div>
        <p className="text-base font-bold">
          {getUiTemplate("orderNumber", locale, { n: String(order.display_number) })}
        </p>
        <p className="text-sm">{getUiMessage(STATUS_KEYS[order.status], locale)}</p>
      </div>
      {done ? (
        <button type="button" onClick={() => onClose(token)} className="shrink-0 text-sm font-semibold underline">
          {getUiMessage("orderDismiss", locale)}
        </button>
      ) : null}
    </div>
  );
}
