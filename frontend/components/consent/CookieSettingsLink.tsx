"use client";

import { useSyncExternalStore } from "react";
import { openCookieSettings } from "@/lib/consent";
import { CONSENT_STRINGS } from "@/lib/consentI18n";
import { isLocaleCode } from "@/lib/locales";

function subscribeLang(cb: () => void): () => void {
  const mo = new MutationObserver(cb);
  mo.observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  return () => mo.disconnect();
}

/** Footer link that reopens the consent panel. `lang` overrides <html lang> when the page has its own. */
export default function CookieSettingsLink({ lang, className }: { lang?: string; className?: string }) {
  const htmlLang = useSyncExternalStore(
    subscribeLang,
    () => document.documentElement.lang,
    () => "",
  );
  const code = (lang ?? htmlLang).toLowerCase().split("-")[0];
  const label = CONSENT_STRINGS[isLocaleCode(code) ? code : "en"].footerLink;
  return (
    <button type="button" onClick={openCookieSettings} className={className}>
      {label}
    </button>
  );
}
