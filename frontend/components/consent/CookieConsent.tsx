"use client";

import { Fredoka } from "next/font/google";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import {
  OPEN_SETTINGS_EVENT,
  parseConsent,
  readConsentRaw,
  saveConsent,
  subscribeConsent,
} from "@/lib/consent";
import { CONSENT_STRINGS } from "@/lib/consentI18n";
import { isLocaleCode, isRtlCode, type LocaleCode } from "@/lib/locales";
import CookieMascot from "./CookieMascot";

const fredoka = Fredoka({
  variable: "--font-fredoka",
  subsets: ["latin", "latin-ext", "hebrew"],
  weight: ["500", "600", "700"],
  display: "swap",
});

// <html lang> is the source of truth: some pages only learn the language after their data loads.
function subscribeLang(cb: () => void): () => void {
  const mo = new MutationObserver(cb);
  mo.observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  return () => mo.disconnect();
}
function readLang(): string {
  return document.documentElement.lang || "";
}

// Marketing and app-shell pages get the full friendly card; restaurant menu pages get a slim,
// black-and-white bar that blends into the menu.
const FULL_CARD_ROOTS = new Set(["", "en", "he", "start", "auth", "login", "privacy", "terms", "superadmin"]);

function Switch({
  checked,
  disabled,
  onChange,
  label,
  compact,
}: {
  checked: boolean;
  disabled?: boolean;
  onChange?: (v: boolean) => void;
  label: string;
  compact?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange?.(!checked)}
      className={`relative shrink-0 rounded-full border-2 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60 ${
        compact
          ? `h-5 w-9 border-zinc-900 focus-visible:outline-zinc-900 ${checked ? "bg-zinc-900" : "bg-white"}`
          : `h-6 w-10 border-espresso focus-visible:outline-fresh-green ${checked ? "bg-fresh-green" : "bg-ticket"}`
      }`}
    >
      <span
        className={`absolute top-px rounded-full border-2 transition-all ${
          compact
            ? `h-3 w-3 ${checked ? "start-[calc(100%-1.0625rem)] border-white bg-white" : "start-px border-zinc-900 bg-zinc-900"}`
            : `h-3.5 w-3.5 border-espresso bg-parchment ${checked ? "start-[calc(100%-1.1875rem)]" : "start-px"}`
        }`}
      />
    </button>
  );
}

export default function CookieConsent() {
  const rawLang = useSyncExternalStore(subscribeLang, readLang, () => "");
  const code = rawLang.toLowerCase().split("-")[0];
  const lang: LocaleCode = isLocaleCode(code) ? code : "en";
  const t = CONSENT_STRINGS[lang];
  const pathname = usePathname() ?? "/";
  const compact = !FULL_CARD_ROOTS.has(pathname.split("/")[1] ?? "");
  const rtl = isRtlCode(lang);

  // undefined on the server and during hydration, so nothing flashes for returning visitors.
  const raw = useSyncExternalStore(subscribeConsent, readConsentRaw, () => undefined);
  const choice = useMemo(() => (raw === undefined ? undefined : parseConsent(raw)), [raw]);

  // Menu pages only learn their language (URL, saved choice, restaurant default) once the menu
  // data loads, so the slim bar waits a moment instead of flashing the server's default language.
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    const id = window.setTimeout(() => setSettled(true), 1200);
    return () => window.clearTimeout(id);
  }, []);

  const [reopened, setReopened] = useState(false);
  const [customizing, setCustomizing] = useState(false);
  const [analytics, setAnalytics] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const returnFocus = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const open = () => {
      returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setAnalytics(parseConsent(readConsentRaw())?.analytics ?? false);
      setCustomizing(true);
      setReopened(true);
    };
    window.addEventListener(OPEN_SETTINGS_EVENT, open);
    return () => window.removeEventListener(OPEN_SETTINGS_EVENT, open);
  }, []);

  const visible = (choice === null && (!compact || settled)) || reopened;

  const dismiss = useCallback(() => {
    setReopened(false);
    setCustomizing(false);
    returnFocus.current?.focus();
    returnFocus.current = null;
  }, []);

  const decide = useCallback(
    (value: boolean) => {
      saveConsent(value);
      dismiss();
    },
    [dismiss],
  );

  // Move focus to the heading when the panel is opened from the footer or switched to settings.
  useEffect(() => {
    if (visible && (reopened || customizing)) headingRef.current?.focus();
  }, [visible, reopened, customizing]);

  useEffect(() => {
    if (!reopened) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") dismiss();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [reopened, dismiss]);

  if (!visible) return null;

  const privacyHref = lang === "he" ? "/privacy" : "/privacy?lang=en";
  const fredokaFont = { fontFamily: "var(--font-fredoka), var(--font-assistant), system-ui, sans-serif" };

  if (compact) {
    // Slim black-and-white bar for restaurant menu pages: quiet, same choices, same stored consent.
    const btn =
      "rounded-full border border-zinc-900 px-3 py-1 text-xs font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-zinc-900";
    return (
      <div
        className="pointer-events-none fixed inset-x-0 bottom-16 z-[100] flex justify-center px-3"
        dir={rtl ? "rtl" : "ltr"}
        lang={lang}
      >
        <section
          role="dialog"
          aria-modal="false"
          aria-labelledby="tf-consent-title"
          className="pointer-events-auto w-full max-w-md rounded-xl border border-zinc-900 bg-white px-3 py-2.5 text-zinc-900 shadow-sm"
        >
          <h2
            id="tf-consent-title"
            ref={headingRef}
            tabIndex={-1}
            className="text-xs font-bold outline-none"
          >
            {customizing ? t.settingsTitle : t.title}
          </h2>
          {!customizing ? (
            <>
              <p className="mt-0.5 text-[11px] leading-4 text-zinc-600">
                {t.body}{" "}
                <a href={privacyHref} className="underline underline-offset-2">
                  {t.privacy}
                </a>
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <button type="button" onClick={() => decide(true)} className={`${btn} bg-zinc-900 text-white`}>
                  {t.accept}
                </button>
                <button type="button" onClick={() => decide(false)} className={`${btn} bg-white`}>
                  {t.reject}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAnalytics(false);
                    setCustomizing(true);
                  }}
                  className="px-1 text-xs font-semibold text-zinc-600 underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-zinc-900"
                >
                  {t.customize}
                </button>
              </div>
            </>
          ) : (
            <>
              <ul className="mt-1.5 divide-y divide-zinc-200">
                <li className="flex items-center justify-between gap-3 py-1.5">
                  <div>
                    <p className="text-xs font-semibold">
                      {t.necessaryTitle} <span className="font-normal text-zinc-500">· {t.alwaysOn}</span>
                    </p>
                    <p className="text-[11px] leading-4 text-zinc-600">{t.necessaryDesc}</p>
                  </div>
                  <Switch compact checked disabled label={t.necessaryTitle} />
                </li>
                <li className="flex items-center justify-between gap-3 py-1.5">
                  <div>
                    <p className="text-xs font-semibold">{t.analyticsTitle}</p>
                    <p className="text-[11px] leading-4 text-zinc-600">{t.analyticsDesc}</p>
                  </div>
                  <Switch compact checked={analytics} onChange={setAnalytics} label={t.analyticsTitle} />
                </li>
              </ul>
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                <button type="button" onClick={() => decide(analytics)} className={`${btn} bg-zinc-900 text-white`}>
                  {t.save}
                </button>
                {reopened && (
                  <button type="button" onClick={dismiss} className={`${btn} bg-white`}>
                    {t.close}
                  </button>
                )}
                <a href={privacyHref} className="px-1 text-xs text-zinc-600 underline underline-offset-2">
                  {t.privacy}
                </a>
              </div>
            </>
          )}
        </section>
      </div>
    );
  }

  const primary =
    "rounded-full border-2 border-espresso bg-fresh-green px-3 py-2 text-sm font-bold text-white transition active:translate-y-px focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fresh-green";
  const secondary =
    "rounded-full border-2 border-espresso bg-kraft px-3 py-2 text-sm font-bold text-espresso transition active:translate-y-px focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fresh-green";

  return (
    <div
      className={`${fredoka.variable} pointer-events-none fixed inset-x-0 bottom-0 z-[100] flex justify-center px-3 pb-3 pt-8 sm:justify-end sm:px-5 sm:pb-5`}
      dir={rtl ? "rtl" : "ltr"}
      lang={lang}
    >
      <section
        role="dialog"
        aria-modal="false"
        aria-labelledby="tf-consent-title"
        className="pointer-events-auto relative w-full max-w-[22rem] rounded-2xl border-2 border-espresso bg-parchment px-4 pb-4 pt-4 text-espresso shadow-[4px_4px_0_0_#3E2723] motion-safe:animate-[tf-consent-in_.35s_ease-out]"
      >
        <CookieMascot className="tf-cookie-wobble pointer-events-none absolute -top-7 end-3 h-14 w-14 drop-shadow-sm" />
        <span className="sr-only">{t.imgAlt}</span>

        <h2
          id="tf-consent-title"
          ref={headingRef}
          tabIndex={-1}
          className="pe-14 text-lg font-bold leading-tight outline-none"
          style={fredokaFont}
        >
          {customizing ? t.settingsTitle : t.title}
        </h2>

        {!customizing ? (
          <>
            <p className="mt-1.5 text-sm leading-snug text-warm-brown">
              {t.body}{" "}
              <a href={privacyHref} className="font-semibold text-fresh-green underline underline-offset-2">
                {t.privacy}
              </a>
            </p>
            <div className="mt-3 grid grid-cols-2 gap-2">
              <button type="button" onClick={() => decide(true)} className={primary}>
                {t.accept}
              </button>
              <button type="button" onClick={() => decide(false)} className={secondary}>
                {t.reject}
              </button>
            </div>
            <button
              type="button"
              onClick={() => {
                setAnalytics(false);
                setCustomizing(true);
              }}
              className="mt-2.5 w-full text-center text-sm font-semibold text-warm-brown underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fresh-green"
            >
              {t.customize}
            </button>
          </>
        ) : (
          <>
            <ul className="mt-2.5 space-y-2">
              <li className="flex items-start justify-between gap-3 rounded-xl bg-kraft p-2.5">
                <div>
                  <p className="text-sm font-bold">{t.necessaryTitle}</p>
                  <p className="mt-0.5 text-xs leading-snug text-warm-brown">{t.necessaryDesc}</p>
                  <p className="mt-0.5 text-xs font-bold text-fresh-green">{t.alwaysOn}</p>
                </div>
                <Switch checked disabled label={t.necessaryTitle} />
              </li>
              <li className="flex items-start justify-between gap-3 rounded-xl bg-kraft p-2.5">
                <div>
                  <p className="text-sm font-bold">{t.analyticsTitle}</p>
                  <p className="mt-0.5 text-xs leading-snug text-warm-brown">{t.analyticsDesc}</p>
                </div>
                <Switch checked={analytics} onChange={setAnalytics} label={t.analyticsTitle} />
              </li>
            </ul>
            <div className="mt-3 flex items-center gap-2">
              <button type="button" onClick={() => decide(analytics)} className={`${primary} flex-1`}>
                {t.save}
              </button>
              {reopened && (
                <button type="button" onClick={dismiss} className={secondary}>
                  {t.close}
                </button>
              )}
            </div>
            <a
              href={privacyHref}
              className="mt-2.5 block text-center text-sm font-semibold text-fresh-green underline underline-offset-2"
            >
              {t.privacy}
            </a>
          </>
        )}
      </section>
    </div>
  );
}
