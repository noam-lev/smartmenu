"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { audioContext, beep, soundWanted, useWakeLock } from "./useLiveOrders";
import { isReady } from "@/lib/floor";
import { fetchFloor, OwnerApiError, type Floor } from "@/lib/ownerOrdersApi";

const POLL_MS = 4000;
const STALE_MS = 15000;

/** Polls the tables; rings and vibrates for a call, an order to accept or food to serve. */
export function useFloor(slug: string) {
  const [floor, setFloor] = useState<Floor | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const seen = useRef<Set<string> | null>(null);
  const lastOk = useRef(0);
  useWakeLock();

  const refresh = useCallback(async () => {
    try {
      const next = await fetchFloor(slug);
      const orders = next.sessions.flatMap((s) => s.orders);
      const waiting = [
        ...next.calls.map((c) => c.id),
        ...(next.unseated ?? []).map((id) => `new:${id}`),
        ...orders.filter((o) => o.status === "new").map((o) => `new:${o.id}`),
        ...orders.filter(isReady).map((o) => `ready:${o.id}`),
      ];
      if (seen.current && soundWanted() && waiting.some((id) => !seen.current!.has(id))) {
        const audio = audioContext();
        if (audio) beep(audio);
        navigator.vibrate?.(200);
      }
      seen.current = new Set([...(seen.current ?? []), ...waiting]);
      lastOk.current = Date.now();
      setFloor(next);
      setStale(false);
      setError(null);
    } catch (e) {
      if (e instanceof OwnerApiError) setError(e.message);
      if (Date.now() - lastOk.current > STALE_MS) setStale(true);
    }
  }, [slug]);

  useEffect(() => {
    let stopped = false;
    let timer: number | undefined;
    const loop = async () => {
      await refresh();
      if (!stopped) timer = window.setTimeout(() => void loop(), POLL_MS);
    };
    void loop();
    // Browsers play nothing until the page was touched once.
    const unlock = () => void audioContext()?.resume().catch(() => {});
    window.addEventListener("pointerdown", unlock);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      window.removeEventListener("pointerdown", unlock);
    };
  }, [refresh]);

  return { floor, error, stale, refresh };
}
