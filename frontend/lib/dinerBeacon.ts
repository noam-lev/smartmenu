/**
 * What diners look at on a menu page, for the restaurant's own statistics. Nothing is stored
 * on the phone and no cookie is set; the server tells visitors apart for one day only.
 */
import { buildApiUrl } from "./apiBase";

export type DinerEventType =
  | "menu_viewed"
  | "item_opened"
  | "category_viewed"
  | "language_changed"
  | "cart_item_added";

type DinerEvent = { type: DinerEventType; item_id?: string; category_id?: string; locale: string };
export type DinerSource = "qr" | "table" | "link";

const FLUSH_AFTER_MS = 5000;
const MAX_BATCH = 30;

/** How the diner got here, from the link they opened. */
export function dinerSource(search: string): DinerSource {
  const params = new URLSearchParams(search);
  if (params.has("table")) return "table";
  return params.get("src") === "qr" ? "qr" : "link";
}

/** The table whose QR code was scanned, if the link names one. */
export function dinerTable(search: string): number | null {
  const table = Number(new URLSearchParams(search).get("table"));
  return Number.isInteger(table) && table >= 1 && table <= 9999 ? table : null;
}

export function createDinerBeacon(slug: string, menuId: string, source: DinerSource, table: number | null = null) {
  let queue: DinerEvent[] = [];
  let timer: ReturnType<typeof setTimeout> | null = null;
  let lcp: number | null = null;

  const observer =
    typeof PerformanceObserver !== "undefined" &&
    PerformanceObserver.supportedEntryTypes?.includes("largest-contentful-paint")
      ? new PerformanceObserver((list) => {
          const last = list.getEntries().at(-1);
          if (last) lcp = Math.round(last.startTime);
        })
      : null;
  observer?.observe({ type: "largest-contentful-paint", buffered: true });

  const flush = () => {
    if (timer) clearTimeout(timer);
    timer = null;
    while (queue.length) {
      const events = queue.slice(0, MAX_BATCH);
      queue = queue.slice(MAX_BATCH);
      // The load time goes with the view itself, once.
      const carriesLcp = lcp !== null && events.some((e) => e.type === "menu_viewed");
      void fetch(buildApiUrl(`/api/diner/events/${encodeURIComponent(slug)}`), {
        method: "POST",
        keepalive: true,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ menu_id: menuId, source, events, ...(table ? { table } : {}), ...(carriesLcp ? { lcp_ms: lcp } : {}) }),
      }).catch(() => undefined);
    }
  };

  const onHidden = () => {
    if (document.visibilityState === "hidden") flush();
  };
  document.addEventListener("visibilitychange", onHidden);

  return {
    add(event: DinerEvent) {
      queue.push(event);
      timer ??= setTimeout(flush, FLUSH_AFTER_MS);
    },
    close() {
      flush();
      observer?.disconnect();
      document.removeEventListener("visibilitychange", onHidden);
    },
  };
}
