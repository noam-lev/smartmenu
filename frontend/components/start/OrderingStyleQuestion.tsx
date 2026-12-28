"use client";

import { ORDERING_STYLES, type OrderingChoice } from "@/lib/orderingStyles";
import type { StartLang } from "@/lib/startLang";

const TEXT = {
  en: {
    question: "How do guests order at your place? (optional)",
    later: "You can change this any time in the orders settings.",
    table: "With tables: guests order from their phone",
    counter: "No tables (counter or cart): guests order by name",
    waiter: "With tables: only waiters enter orders",
    menu: "No orders, just the menu",
    tables: "How many tables? (optional)",
  },
  he: {
    question: "איך מזמינים אצלכם? (לא חובה)",
    later: "אפשר לשנות בכל רגע בהגדרות ההזמנות.",
    table: "יש שולחנות: הסועדים מזמינים מהטלפון",
    counter: "אין שולחנות (דלפק או עגלה): הסועדים מזמינים לפי שם",
    waiter: "יש שולחנות: רק מלצרים מזינים הזמנות",
    menu: "בלי הזמנות, רק תפריט",
    tables: "כמה שולחנות יש? (לא חובה)",
  },
};

/** Asked with the restaurant details; applied when the menu is published. */
export default function OrderingStyleQuestion({ value, onChange, lang }: {
  value: OrderingChoice | null;
  onChange: (choice: OrderingChoice) => void;
  lang: StartLang;
}) {
  const t = TEXT[lang];
  return (
    <fieldset className="space-y-1 rounded-2xl border border-ticket-rule p-3 text-start">
      <legend className="px-1 text-sm font-medium text-warm-brown">{t.question}</legend>
      {ORDERING_STYLES.map((key) => (
        <label key={key} className="flex min-h-[44px] items-center gap-3 text-sm text-espresso">
          <input type="radio" name="ordering-style" className="h-5 w-5 shrink-0" checked={value?.style === key}
            onChange={() => onChange({ style: key, tables: value?.tables ?? "" })} />
          {t[key]}
        </label>
      ))}
      {value && (value.style === "table" || value.style === "waiter") ? (
        <label className="block text-sm text-warm-brown">
          {t.tables}
          <input type="number" min={1} max={500} inputMode="numeric" value={value.tables}
            onChange={(e) => onChange({ style: value.style, tables: e.target.value })}
            className="mt-1 w-full rounded-xl border border-[#BCAAA4] px-3 py-2 text-base" />
        </label>
      ) : null}
      <p className="text-xs text-[#795548]">{t.later}</p>
    </fieldset>
  );
}
