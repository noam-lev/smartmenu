"use client";

import { Fredoka } from "next/font/google";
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

function Switch({
  checked,
  disabled,
  onChange,
  label,
}: {
  checked: boolean;
  disabled?: boolean;
  onChange?: (v: boolean) => void;
  label: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange?.(!checked)}
      className={`relative h-7 w-12 shrink-0 rounded-full border-2 border-espresso transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fresh-green disabled:opacity-60 ${
        checked ? "bg-fresh-green" : "bg-ticket"
      }`}
    >
      <span
        className={`absolute top-0.5 h-4 w-4 rounded-full border-2 border-espresso bg-parchment transition-all ${
          checked ? "start-[calc(100%-1.375rem)]" : "start-0.5"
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
  const rtl = isRtlCode(lang);

  // undefined on the server and during hydration, so nothing flashes for returning visitors.
  const raw = useSyncExternalStore(subscribeConsent, readConsentRaw, () => undefined);
  const choice = useMemo(() => (raw === undefined ? undefined : parseConsent(raw)), [raw]);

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

  const visible = choice === null || reopened;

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

  return (
    <div
      className={`${fredoka.variable} pointer-events-none fixed inset-x-0 bottom-0 z-[100] flex justify-center px-3 pb-3 pt-10 sm:justify-end sm:px-5 sm:pb-5`}
      dir={rtl ? "rtl" : "ltr"}
      lang={lang}
    >
      <section
        role="dialog"
        aria-modal="false"
        aria-labelledby="tf-consent-title"
        className="pointer-events-auto relative w-full max-w-md rounded-3xl border-2 border-espresso bg-parchment px-5 pb-5 pt-6 text-espresso shadow-[5px_5px_0_0_#3E2723] motion-safe:animate-[tf-consent-in_.35s_ease-out]"
      >
        <CookieMascot className="tf-cookie-wobble pointer-events-none absolute -top-9 end-4 h-[4.5rem] w-[4.5rem] drop-shadow-sm" />
        <span className="sr-only">{t.imgAlt}</span>

        <h2
          id="tf-consent-title"
          ref={headingRef}
          tabIndex={-1}
          className="pe-20 text-xl font-bold leading-tight outline-none"
          style={{ fontFamily: "var(--font-fredoka), var(--font-assistant), system-ui, sans-serif" }}
        >
          {customizing ? t.settingsTitle : t.title}
        </h2>

        {!customizing ? (
          <>
            <p className="mt-2 text-[15px] leading-relaxed text-warm-brown">
              {t.body}{" "}
              <a href={privacyHref} className="font-semibold text-fresh-green underline underline-offset-2">
                {t.privacy}
              </a>
            </p>
            <div className="mt-4 grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => decide(true)}
                className="rounded-full border-2 border-espresso bg-fresh-green px-4 py-2.5 text-[15px] font-bold text-white transition active:translate-y-px focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fresh-green"
              >
                {t.accept}
              </button>
              <button
                type="button"
                onClick={() => decide(false)}
                className="rounded-full border-2 border-espresso bg-kraft px-4 py-2.5 text-[15px] font-bold text-espresso transition active:translate-y-px focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fresh-green"
              >
                {t.reject}
              </button>
            </div>
            <button
              type="button"
              onClick={() => {
                setAnalytics(false);
                setCustomizing(true);
              }}
              className="mt-3 w-full text-center text-sm font-semibold text-warm-brown underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fresh-green"
            >
              {t.customize}
            </button>
          </>
        ) : (
          <>
            <ul className="mt-3 space-y-3">
              <li className="flex items-start justify-between gap-3 rounded-2xl bg-kraft p-3">
                <div>
                  <p className="font-bold">{t.necessaryTitle}</p>
                  <p className="mt-0.5 text-sm leading-snug text-warm-brown">{t.necessaryDesc}</p>
                  <p className="mt-1 text-xs font-bold text-fresh-green">{t.alwaysOn}</p>
                </div>
                <Switch checked disabled label={t.necessaryTitle} />
              </li>
              <li className="flex items-start justify-between gap-3 rounded-2xl bg-kraft p-3">
                <div>
                  <p className="font-bold">{t.analyticsTitle}</p>
                  <p className="mt-0.5 text-sm leading-snug text-warm-brown">{t.analyticsDesc}</p>
                </div>
                <Switch checked={analytics} onChange={setAnalytics} label={t.analyticsTitle} />
              </li>
            </ul>
            <div className="mt-4 flex items-center gap-2">
              <button
                type="button"
                onClick={() => decide(analytics)}
                className="flex-1 rounded-full border-2 border-espresso bg-fresh-green px-4 py-2.5 text-[15px] font-bold text-white transition active:translate-y-px focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fresh-green"
              >
                {t.save}
              </button>
              {reopened && (
                <button
                  type="button"
                  onClick={dismiss}
                  className="rounded-full border-2 border-espresso bg-kraft px-4 py-2.5 text-[15px] font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fresh-green"
                >
                  {t.close}
                </button>
              )}
            </div>
            <a
              href={privacyHref}
              className="mt-3 block text-center text-sm font-semibold text-fresh-green underline underline-offset-2"
            >
              {t.privacy}
            </a>
          </>
        )}
      </section>
    </div>
  );
}
