"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  SUPERADMIN_LANG_KEY,
  parseSuperadminLang,
  translate,
  type SuperadminLang,
} from "../lib/superadminI18n";

type Ctx = {
  lang: SuperadminLang;
  setLang: (l: SuperadminLang) => void;
  dir: "rtl" | "ltr";
  t: (key: string, vars?: Record<string, string | number>) => string;
};

const SuperadminLangContext = createContext<Ctx | null>(null);

/** Superadmin-only UI language. Stored in this browser; unrelated to any restaurant's locale. */
export function SuperadminLangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<SuperadminLang>("en");

  useEffect(() => {
    try {
      const stored = parseSuperadminLang(window.localStorage.getItem(SUPERADMIN_LANG_KEY));
      if (stored) setLangState(stored);
    } catch {
      /* storage unavailable: keep default */
    }
  }, []);

  const setLang = useCallback((next: SuperadminLang) => {
    setLangState(next);
    try {
      window.localStorage.setItem(SUPERADMIN_LANG_KEY, next);
    } catch {
      /* ignore */
    }
  }, []);

  const value = useMemo<Ctx>(
    () => ({
      lang,
      setLang,
      dir: lang === "he" ? "rtl" : "ltr",
      t: (key, vars) => translate(lang, key, vars),
    }),
    [lang, setLang],
  );

  return <SuperadminLangContext.Provider value={value}>{children}</SuperadminLangContext.Provider>;
}

export function useSuperadminLang(): Ctx {
  const ctx = useContext(SuperadminLangContext);
  if (!ctx) throw new Error("useSuperadminLang must be used inside SuperadminLangProvider");
  return ctx;
}
