"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ORDERING_STYLES, preferencesForStyle, type OrderingStyle } from "@/lib/orderingStyles";
import { fetchOrderingSettings, saveOrderingSettings, type OrderingSettingsView } from "@/lib/ownerOrdersApi";
import type { StartLang } from "@/lib/startLang";

const TEXT = {
  en: {
    question: "How do guests order at your place?",
    later: "You can change this any time in the orders settings.",
    table: "With tables: guests order from their phone",
    counter: "No tables (counter or cart): guests order by name",
    waiter: "With tables: only waiters enter orders",
    menu: "No orders, just the menu",
    tables: "How many tables? (optional)",
    save: "Save",
    saved: "Done. New orders will appear on the orders screen.",
    savedMenu: "Done. Your menu is view-only.",
    open: "Open the orders screen",
  },
  he: {
    question: "איך מזמינים אצלכם?",
    later: "אפשר לשנות בכל רגע בהגדרות ההזמנות.",
    table: "יש שולחנות: הסועדים מזמינים מהטלפון",
    counter: "אין שולחנות (דלפק או עגלה): הסועדים מזמינים לפי שם",
    waiter: "יש שולחנות: רק מלצרים מזינים הזמנות",
    menu: "בלי הזמנות, רק תפריט",
    tables: "כמה שולחנות יש? (לא חובה)",
    save: "שמירה",
    saved: "מעולה. הזמנות חדשות יופיעו במסך ההזמנות.",
    savedMenu: "מעולה. התפריט לצפייה בלבד.",
    open: "לפתיחת מסך ההזמנות",
  },
};

/** Asked once, after publishing. Hidden when the plan has no ordering or it is already set up. */
export default function OrderingStyleQuestion({ slug, lang }: { slug: string; lang: StartLang }) {
  const t = TEXT[lang];
  const [view, setView] = useState<OrderingSettingsView | null>(null);
  const [style, setStyle] = useState<OrderingStyle | null>(null);
  const [tables, setTables] = useState("");
  const [done, setDone] = useState<OrderingStyle | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // The question is optional: if this fails the settings screen is still there.
    fetchOrderingSettings(slug).then(setView).catch(() => {});
  }, [slug]);

  if (!view?.allowed || Object.values(view.ordering.channels).some(Boolean)) return null;

  if (done) {
    return (
      <div className="rounded-2xl border border-ticket-rule p-4 text-sm text-warm-brown" role="status">
        <p>{done === "menu" ? t.savedMenu : t.saved}</p>
        {done === "menu" ? null : (
          <Link href={`/restaurants/${slug}/admin/orders`} className="font-semibold underline">{t.open}</Link>
        )}
      </div>
    );
  }

  async function save() {
    if (!style || !view) return;
    setBusy(true);
    setError(null);
    try {
      await saveOrderingSettings(slug, {
        ordering: preferencesForStyle(style, Number(tables) || null),
        tax: view.tax,
        country: view.country,
      });
      setDone(style);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <fieldset className="space-y-2 rounded-2xl border border-ticket-rule p-4 text-start">
      <legend className="px-1 text-base font-bold text-espresso">{t.question}</legend>
      {ORDERING_STYLES.map((key) => (
        <label key={key} className="flex min-h-[44px] items-center gap-3 text-sm text-espresso">
          <input type="radio" name="ordering-style" className="h-5 w-5 shrink-0" checked={style === key} onChange={() => setStyle(key)} />
          {t[key]}
        </label>
      ))}
      {style === "table" || style === "waiter" ? (
        <label className="block text-sm text-warm-brown">
          {t.tables}
          <input type="number" min={1} max={500} inputMode="numeric" value={tables} onChange={(e) => setTables(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#BCAAA4] px-3 py-2 text-base" />
        </label>
      ) : null}
      <button type="button" disabled={!style || busy} onClick={() => void save()}
        className="w-full rounded-xl bg-fresh-green px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60">
        {t.save}
      </button>
      <p className="text-xs text-warm-brown">{t.later}</p>
      {error ? <p role="alert" className="text-xs text-terracotta">{error}</p> : null}
    </fieldset>
  );
}
