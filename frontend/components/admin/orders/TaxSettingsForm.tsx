"use client";

import { useState } from "react";

import { useFadingStatus } from "@/hooks/useFadingStatus";
import type { OrdersMessages } from "@/lib/ordersI18n";
import { saveOrderingSettings, type OrderingSettingsView } from "@/lib/ownerOrdersApi";
import type { Locale } from "@/types/menu";

type Props = {
  slug: string;
  t: OrdersMessages;
  locale: Locale;
  view: OrderingSettingsView;
  onSaved: (view: OrderingSettingsView) => void;
};

function countryName(code: string, locale: Locale): string {
  try {
    return new Intl.DisplayNames([locale], { type: "region" }).of(code) ?? code;
  } catch {
    return code;
  }
}

/** Off by default: the prices the owner writes are what the diner pays. */
export default function TaxSettingsForm({ slug, t, locale, view, onSaved }: Props) {
  const [enabled, setEnabled] = useState(view.tax.mode === "exclusive");
  const [country, setCountry] = useState(view.country);
  const [rate, setRate] = useState(view.tax.rate ? String(view.tax.rate) : "");
  const [label, setLabel] = useState(view.tax.label);
  const [status, setStatus] = useState<string | null>(null);
  useFadingStatus(status, t.saved, setStatus);
  const [isSaving, setIsSaving] = useState(false);

  // The country only fills in a suggested rate; it never turns tax on.
  function chooseCountry(code: string) {
    setCountry(code);
    const preset = view.tax_countries.find((c) => c.code === code);
    if (!preset) return;
    setRate(preset.rate === null ? "" : String(preset.rate));
    setLabel(preset.label);
  }

  async function save() {
    setIsSaving(true);
    setStatus(null);
    try {
      const next = await saveOrderingSettings(slug, {
        ordering: view.ordering,
        country,
        tax: enabled
          ? { mode: "exclusive", rate: Number(rate) || 0, label: label.trim() }
          : { mode: "none", rate: 0, label: "" },
      });
      onSaved(next);
      setStatus(t.saved);
    } catch (e) {
      setStatus((e as Error).message);
    } finally {
      setIsSaving(false);
    }
  }

  const input = "mt-1 w-full rounded-xl border border-zinc-200 bg-white px-3 py-2 text-base text-zinc-900";

  return (
    <div className="mx-auto max-w-xl space-y-4">
      <section className="space-y-3 rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
        <h2 className="text-base font-semibold text-zinc-900">{t.taxTitle}</h2>
        <label className="flex min-h-[44px] items-center gap-3 text-sm font-semibold text-zinc-900">
          <input type="checkbox" className="h-5 w-5 shrink-0" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          {t.taxEnable}
        </label>
        <p className="text-xs text-zinc-500">{enabled ? t.taxOnHint : t.taxOffHint}</p>
        {enabled ? (
          <>
            <label className="block text-sm text-zinc-700">
              {t.country}
              <select className={input} value={country} onChange={(e) => chooseCountry(e.target.value)}>
                <option value="">{t.countryNone}</option>
                {view.tax_countries.map((c) => (
                  <option key={c.code} value={c.code}>{countryName(c.code, locale)}</option>
                ))}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label className="block text-sm text-zinc-700">
                {t.taxRate}
                <input type="number" min={0} max={100} step="0.01" inputMode="decimal" className={input} value={rate} onChange={(e) => setRate(e.target.value)} />
              </label>
              <label className="block text-sm text-zinc-700">
                {t.taxLabel}
                <input className={input} maxLength={30} value={label} onChange={(e) => setLabel(e.target.value)} />
              </label>
            </div>
          </>
        ) : null}
      </section>
      <button type="button" disabled={isSaving} onClick={() => void save()} className="min-h-[48px] w-full rounded-2xl bg-zinc-900 text-base font-semibold text-white disabled:bg-zinc-300">
        {t.save}
      </button>
      {status ? <p role="status" className="text-center text-sm text-zinc-600">{status}</p> : null}
    </div>
  );
}
