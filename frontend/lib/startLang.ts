"use client";

import { useSyncExternalStore } from "react";

export type StartLang = "he" | "en";

const KEY = "tafrito_lang";
const EVENT = "tafrito-lang-change";

function isLang(v: unknown): v is StartLang {
  return v === "he" || v === "en";
}

/**
 * The language of the sign-up flow: ?lang= (set by the landing page), else the visitor's last choice,
 * else their browser language. International by default: anything that is not Hebrew gets English.
 */
function read(): StartLang {
  if (typeof window === "undefined") return "en";
  const fromUrl = new URLSearchParams(window.location.search).get("lang");
  if (isLang(fromUrl)) return fromUrl;
  try {
    const stored = window.localStorage.getItem(KEY);
    if (isLang(stored)) return stored;
  } catch {
    /* storage unavailable */
  }
  const cookie = document.cookie.match(/(?:^|; )tf_lang=(he|en)/)?.[1];
  if (isLang(cookie)) return cookie;
  return (navigator.language || "en").toLowerCase().startsWith("he") ? "he" : "en";
}

function subscribe(cb: () => void): () => void {
  window.addEventListener(EVENT, cb);
  window.addEventListener("popstate", cb);
  return () => {
    window.removeEventListener(EVENT, cb);
    window.removeEventListener("popstate", cb);
  };
}

export function setStartLang(lang: StartLang): void {
  try {
    window.localStorage.setItem(KEY, lang);
  } catch {
    /* ignore */
  }
  document.cookie = `tf_lang=${lang}; path=/; max-age=31536000; samesite=lax`;
  const url = new URL(window.location.href);
  if (url.searchParams.has("lang")) {
    url.searchParams.set("lang", lang);
    window.history.replaceState(null, "", url.toString());
  }
  window.dispatchEvent(new Event(EVENT));
}

export function useStartLang(): StartLang {
  return useSyncExternalStore(subscribe, read, () => "en");
}
