"use client";

import { useState } from "react";

import PrinterManager from "./PrinterManager";
import StaffManager from "./StaffManager";

import type { OrdersMessages } from "@/lib/ordersI18n";
import {
  saveOrderingSettings,
  unblockAllSenders,
  type OrderingPreferences,
  type OrderingSettingsView,
  type TaxPreferences,
} from "@/lib/ownerOrdersApi";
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

export default function OrderSettingsForm({ slug, t, locale, view, onSaved }: Props) {
  const [ordering, setOrdering] = useState<OrderingPreferences>(view.ordering);
  const [country, setCountry] = useState(view.country);
  const [taxMode, setTaxMode] = useState<TaxPreferences["mode"]>(view.tax.mode);
  const [rate, setRate] = useState(view.tax.rate ? String(view.tax.rate) : "");
  const [label, setLabel] = useState(view.tax.label);
  const [status, setStatus] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  function chooseCountry(code: string) {
    setCountry(code);
    const preset = view.tax_countries.find((c) => c.code === code);
    if (!preset) return;
    setTaxMode(preset.mode);
    setRate(preset.rate === null ? "" : String(preset.rate));
    setLabel(preset.label);
  }

  async function save() {
    setIsSaving(true);
    setStatus(null);
    try {
      const next = await saveOrderingSettings(slug, {
        ordering,
        country,
        tax: { mode: taxMode, rate: taxMode === "none" ? 0 : Number(rate) || 0, label: label.trim() },
      });
      onSaved(next);
      setStatus(t.saved);
    } catch (e) {
      setStatus((e as Error).message);
    } finally {
      setIsSaving(false);
    }
  }

  const card = "rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm";
  const input = "mt-1 w-full rounded-xl border border-zinc-200 bg-white px-3 py-2 text-base text-zinc-900";
  const check = (checked: boolean, text: string, onChange: (v: boolean) => void) => (
    <label className="flex min-h-[44px] items-center gap-3 text-sm text-zinc-900">
      <input type="checkbox" className="h-5 w-5 shrink-0" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {text}
    </label>
  );
  const channel = (key: keyof OrderingPreferences["channels"], text: string) =>
    check(ordering.channels[key], text, (v) => setOrdering({ ...ordering, channels: { ...ordering.channels, [key]: v } }));

  return (
    <div className="mx-auto max-w-xl space-y-4">
      <section className={card}>
        <h2 className="text-base font-semibold text-zinc-900">{t.channelsTitle}</h2>
        <div className="mt-2">
          {channel("table", t.channelTable)}
          {channel("general", t.channelGeneral)}
          {channel("named", t.channelNamed)}
          {channel("waiter", t.channelWaiter)}
        </div>
        <p className="text-xs text-zinc-500">{t.channelsHint}</p>
        <label className="mt-3 block text-sm text-zinc-700">
          {t.tableCount}
          <input
            type="number" min={1} max={500} inputMode="numeric" className={input}
            value={ordering.table_count ?? ""}
            onChange={(e) => setOrdering({ ...ordering, table_count: e.target.value ? Number(e.target.value) : null })}
          />
        </label>
        <div className="mt-2">
          {check(ordering.waiter_call, t.waiterCall, (v) => setOrdering({ ...ordering, waiter_call: v }))}
          {check(ordering.auto_accept, t.autoAccept, (v) => setOrdering({ ...ordering, auto_accept: v }))}
        </div>
      </section>

      <section className={`${card} space-y-3`}>
        <h2 className="text-base font-semibold text-zinc-900">{t.taxTitle}</h2>
        <label className="block text-sm text-zinc-700">
          {t.country}
          <select className={input} value={country} onChange={(e) => chooseCountry(e.target.value)}>
            <option value="">{t.countryNone}</option>
            {view.tax_countries.map((c) => (
              <option key={c.code} value={c.code}>{countryName(c.code, locale)}</option>
            ))}
          </select>
        </label>
        <label className="block text-sm text-zinc-700">
          {t.taxMode}
          <select className={input} value={taxMode} onChange={(e) => setTaxMode(e.target.value as TaxPreferences["mode"])}>
            <option value="none">{t.taxModeNone}</option>
            <option value="inclusive">{t.taxModeInclusive}</option>
            <option value="exclusive">{t.taxModeExclusive}</option>
          </select>
        </label>
        {taxMode !== "none" ? (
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
        ) : null}
        <p className="text-xs text-zinc-500">{t.taxHint}</p>
      </section>

      {view.ordering.channels.waiter ? <StaffManager slug={slug} t={t} /> : null}
      {view.allowed ? <PrinterManager slug={slug} t={t} locale={locale} /> : null}

      <button type="button" disabled={isSaving} onClick={() => void save()} className="min-h-[48px] w-full rounded-2xl bg-zinc-900 text-base font-semibold text-white disabled:bg-zinc-300">
        {t.save}
      </button>
      {status ? <p role="status" className="text-center text-sm text-zinc-600">{status}</p> : null}
      <button
        type="button"
        className="w-full text-sm text-zinc-500 underline"
        onClick={() => void unblockAllSenders(slug).then(() => setStatus(t.unblocked)).catch((e: Error) => setStatus(e.message))}
      >
        {t.unblock}
      </button>
    </div>
  );
}
