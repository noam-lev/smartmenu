"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { fetchOrders, OwnerApiError, type OrdersSnapshot } from "@/lib/ownerOrdersApi";

const POLL_MS = 4000;
const STALE_MS = 15000;
const SOUND_KEY = "tafrito-orders-sound";

// One context for the whole visit: switching tabs must not silence the screen again.
let sharedAudio: AudioContext | null = null;

export function audioContext(): AudioContext | null {
  if (typeof AudioContext === "undefined") return null;
  return (sharedAudio ??= new AudioContext());
}

/** On unless this device turned it off. */
export function soundWanted(): boolean {
  try {
    return localStorage.getItem(SOUND_KEY) !== "off";
  } catch {
    return true;
  }
}

/** Short two-tone beep; the context must have been created by a user gesture. */
export function beep(audio: AudioContext) {
  [880, 1175].forEach((frequency, i) => {
    const osc = audio.createOscillator();
    const gain = audio.createGain();
    osc.frequency.value = frequency;
    gain.gain.value = 0.25;
    osc.connect(gain).connect(audio.destination);
    osc.start(audio.currentTime + i * 0.18);
    osc.stop(audio.currentTime + i * 0.18 + 0.15);
  });
}

/** Keeps a phone or tablet from switching its screen off while the page is open. */
export function useWakeLock() {
  useEffect(() => {
    let lock: { release: () => Promise<void> } | null = null;
    const nav = navigator as Navigator & {
      wakeLock?: { request: (type: "screen") => Promise<{ release: () => Promise<void> }> };
    };
    const acquire = () => {
      if (document.visibilityState !== "visible") return;
      nav.wakeLock?.request("screen").then((l) => (lock = l)).catch(() => {});
    };
    acquire();
    document.addEventListener("visibilitychange", acquire);
    return () => {
      document.removeEventListener("visibilitychange", acquire);
      void lock?.release().catch(() => {});
    };
  }, []);
}

/** Polls the open orders, rings for new ones and keeps the screen awake. */
export function useLiveOrders(slug: string) {
  const [snapshot, setSnapshot] = useState<OrdersSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stale, setStale] = useState(false);
  const [sound, setSound] = useState(soundWanted);
  // Browsers play nothing until the page was touched once.
  const [soundBlocked, setSoundBlocked] = useState(false);
  const soundRef = useRef(sound);
  const seen = useRef<Set<string> | null>(null);
  const lastOk = useRef(0);

  const refresh = useCallback(async () => {
    try {
      const next = await fetchOrders(slug);
      // New orders and table calls both ring.
      const waiting = [
        ...next.orders.filter((o) => o.status === "new").map((o) => o.id),
        ...(next.calls ?? []).map((c) => c.id),
      ];
      const audio = soundRef.current ? audioContext() : null;
      if (seen.current && audio && waiting.some((id) => !seen.current!.has(id))) beep(audio);
      seen.current = new Set([...(seen.current ?? []), ...waiting]);
      lastOk.current = Date.now();
      setSnapshot(next);
      setStale(false);
      setError(null);
    } catch (e) {
      // A refusal is worth showing at once; a dropped connection only after a while.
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
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [refresh]);

  useWakeLock();

  useEffect(() => {
    soundRef.current = sound;
    const audio = sound ? audioContext() : null;
    if (!audio) return;
    const check = () => setSoundBlocked(audio.state !== "running");
    const unlock = () => void audio.resume().then(check).catch(() => {});
    audio.addEventListener("statechange", check);
    window.addEventListener("pointerdown", unlock);
    window.addEventListener("keydown", unlock);
    unlock();
    const timer = window.setTimeout(check, 300);
    return () => {
      window.clearTimeout(timer);
      audio.removeEventListener("statechange", check);
      window.removeEventListener("pointerdown", unlock);
      window.removeEventListener("keydown", unlock);
    };
  }, [sound]);

  const toggleSound = useCallback(() => {
    const audio = audioContext();
    // While the browser still blocks it, the button's job is to unblock, not to mute.
    const next = soundBlocked ? true : !soundRef.current;
    soundRef.current = next;
    setSound(next);
    try {
      localStorage.setItem(SOUND_KEY, next ? "on" : "off");
    } catch {
      // private mode: the choice lasts until the page is closed
    }
    if (next && audio) void audio.resume().then(() => beep(audio)).catch(() => {});
    if (next) setSoundBlocked(false);
  }, [soundBlocked]);

  return { snapshot, error, stale, sound, soundBlocked: sound && soundBlocked, toggleSound, refresh };
}
