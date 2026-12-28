"use client";

import { useState } from "react";

import { useFadingStatus } from "@/hooks/useFadingStatus";
import BlockedSenders from "./BlockedSenders";
import PrinterManager from "./PrinterManager";
import type { OrdersMessages } from "@/lib/ordersI18n";
import {
  saveOrderingSettings,
  type OrderingPreferences,
  type OrderingSettingsView,
} from "@/lib/ownerOrdersApi";
import { tenantHref } from "@/lib/tenantLocale";
import type { Locale } from "@/types/menu";

type Props = {
  slug: string;
  t: OrdersMessages;
  locale: Locale;
  view: OrderingSettingsView;
  onSaved: (view: OrderingSettingsView) => void;
};

export default function OrderSettingsForm({ slug, t, locale, view, onSaved }: Props) {
  const [ordering, setOrdering] = useState<OrderingPreferences>(view.ordering);
  const [status, setStatus] = useState<string | null>(null);
  useFadingStatus(status, t.saved, setStatus);
  const [isSaving, setIsSaving] = useState(false);

  async function save() {
    setIsSaving(true);
    setStatus(null);
    try {
      const next = await saveOrderingSettings(slug, {
        // An emptied field means the default; the server accepts 2 to 20.
        ordering: { ...ordering, table_reject_from: Math.min(20, Math.max(2, ordering.table_reject_from || 4)) },
        country: view.country,
        tax: view.tax,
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
  const radio = (name: string, checked: boolean, text: string, hint: string, onSelect: () => void) => (
    <label className="flex min-h-[44px] items-start gap-3 py-1 text-sm text-zinc-900">
      <input type="radio" name={name} className="mt-0.5 h-5 w-5 shrink-0" checked={checked} onChange={onSelect} />
      <span>
        {text}
        <span className="block text-xs text-zinc-500">{hint}</span>
      </span>
    </label>
  );

  // The two questions the owner answers; the stored channels follow from them.
  const tables = ordering.tables;
  const who = ordering.channels.table || ordering.channels.named ? "diners" : ordering.channels.waiter ? "staff" : "none";
  const pickup = tables && ordering.channels.named;
  const apply = (next: { tables?: boolean; who?: typeof who; pickup?: boolean; staff?: boolean }) => {
    const hasTables = next.tables ?? tables;
    const by = next.who ?? who;
    const diners = by === "diners";
    setOrdering({
      ...ordering,
      tables: hasTables,
      channels: {
        table: diners && hasTables,
        named: diners && (!hasTables || (next.pickup ?? pickup)),
        waiter: by === "staff" || (diners && (next.staff ?? ordering.channels.waiter)),
      },
      waiter_call: hasTables && ordering.waiter_call,
    });
  };

  return (
    <div className="mx-auto max-w-xl space-y-4">
      <section className={card}>
        <h2 className="text-base font-semibold text-zinc-900">{t.tablesTitle}</h2>
        <div className="mt-2">
          {radio("tables", tables, t.withTables, t.withTablesHint, () => apply({ tables: true }))}
          {radio("tables", !tables, t.withoutTables, t.withoutTablesHint, () => apply({ tables: false }))}
        </div>
        {tables ? (
          <>
            <label className="mt-2 block text-sm text-zinc-700">
              {t.tableCount}
              <input
                type="number" min={1} max={500} inputMode="numeric" className={input}
                value={ordering.table_count ?? ""}
                onChange={(e) => setOrdering({ ...ordering, table_count: e.target.value ? Number(e.target.value) : null })}
              />
            </label>
            <div className="mt-2">
              {check(ordering.waiter_call, t.waiterCall, (v) => setOrdering({ ...ordering, waiter_call: v }))}
            </div>
          </>
        ) : null}
      </section>

      <section className={card}>
        <h2 className="text-base font-semibold text-zinc-900">{t.whoTitle}</h2>
        <div className="mt-2">
          {radio("who", who === "diners", t.whoDiners, tables ? t.whoDinersTablesHint : t.whoDinersNamedHint, () => apply({ who: "diners" }))}
          {who === "diners" ? (
            <div className="ms-8">
              {tables ? check(pickup, t.alsoPickup, (v) => apply({ pickup: v })) : null}
              {check(ordering.channels.waiter, t.alsoStaff, (v) => apply({ staff: v }))}
            </div>
          ) : null}
          {radio("who", who === "staff", t.whoStaff, t.whoStaffHint, () => apply({ who: "staff" }))}
          {radio("who", who === "none", t.whoNone, t.whoNoneHint, () => apply({ who: "none" }))}
        </div>
        {who !== "none" ? (
          <div className="mt-2">
            {check(ordering.auto_accept, t.autoAccept, (v) => setOrdering({ ...ordering, auto_accept: v }))}
          </div>
        ) : null}
        {who === "diners" && tables ? (
          <label className="mt-3 block text-sm text-zinc-700">
            {t.rejectFrom}
            <input
              type="number" min={2} max={20} inputMode="numeric" className={input}
              value={ordering.table_reject_from || ""}
              onChange={(e) => setOrdering({ ...ordering, table_reject_from: Number(e.target.value) })}
            />
            <span className="text-xs text-zinc-500">{t.rejectFromHint}</span>
          </label>
        ) : null}
      </section>

      {view.allowed ? <PrinterManager slug={slug} t={t} locale={locale} /> : null}
      {view.ordering.channels.waiter ? (
        <a href={tenantHref(`/restaurants/${encodeURIComponent(slug)}/admin/team`, locale)} className="block text-sm font-semibold text-zinc-700 underline">
          {t.teamLink}
        </a>
      ) : null}

      <button type="button" disabled={isSaving} onClick={() => void save()} className="min-h-[48px] w-full rounded-2xl bg-zinc-900 text-base font-semibold text-white disabled:bg-zinc-300">
        {t.save}
      </button>
      {status ? <p role="status" className="text-center text-sm text-zinc-600">{status}</p> : null}
      <BlockedSenders slug={slug} t={t} locale={locale} />
    </div>
  );
}
