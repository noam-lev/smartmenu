"use client";

import { useEffect, useState } from "react";

import { useSuperadminLang } from "@/context/SuperadminLangContext";
import { fetchTaxCountries, saveTaxCountries } from "@/lib/superadminApi";
import type { TaxCountry } from "@/lib/ownerOrdersApi";

type Row = { code: string; rate: string; label: string; mode: TaxCountry["mode"] };

/** Default tax per country, used to pre-fill the restaurant's tax form. */
export default function TaxCountriesCard() {
  const { t } = useSuperadminLang();
  const [rows, setRows] = useState<Row[]>([]);
  const [status, setStatus] = useState<string | null>(null);
  const toRows = (list: TaxCountry[]) => list.map((c) => ({ ...c, rate: c.rate === null ? "" : String(c.rate) }));

  useEffect(() => {
    fetchTaxCountries()
      .then((list) => setRows(toRows(list)))
      .catch((e: Error) => setStatus(e.message));
  }, []);

  async function save() {
    try {
      const saved = await saveTaxCountries(
        rows.filter((r) => r.code).map((r) => ({ ...r, rate: r.rate ? Number(r.rate) : null })),
      );
      setRows(toRows(saved));
      setStatus(t("limits.saved"));
    } catch (e) {
      setStatus((e as Error).message);
    }
  }

  const update = (i: number, patch: Partial<Row>) => setRows(rows.map((r, n) => (n === i ? { ...r, ...patch } : r)));
  const input = "w-full min-w-0 rounded-lg border border-zinc-200 px-2 py-1.5 text-sm";

  return (
    <section className="w-full rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm sm:p-5">
      <h2 className="text-base font-semibold text-zinc-900">{t("tax.title")}</h2>
      <p className="mt-1 text-sm text-zinc-500">{t("tax.hint")}</p>
      <div className="mt-3 space-y-2">
        {rows.map((row, i) => (
          <div key={i} className="grid grid-cols-[4rem_5rem_1fr_7rem] gap-2">
            <input className={input} aria-label={t("tax.code")} placeholder={t("tax.code")} maxLength={2} value={row.code} onChange={(e) => update(i, { code: e.target.value.toUpperCase() })} />
            <input className={input} aria-label={t("tax.rate")} placeholder="%" inputMode="decimal" value={row.rate} onChange={(e) => update(i, { rate: e.target.value })} />
            <input className={input} aria-label={t("tax.label")} placeholder={t("tax.label")} value={row.label} onChange={(e) => update(i, { label: e.target.value })} />
            <select className={input} aria-label={t("tax.mode")} value={row.mode} onChange={(e) => update(i, { mode: e.target.value as Row["mode"] })}>
              <option value="inclusive">{t("tax.inclusive")}</option>
              <option value="exclusive">{t("tax.exclusive")}</option>
            </select>
          </div>
        ))}
      </div>
      <div className="mt-3 flex gap-2">
        <button type="button" onClick={() => setRows([...rows, { code: "", rate: "", label: "", mode: "inclusive" }])} className="rounded-xl border border-zinc-200 px-3 py-2 text-sm font-medium">
          {t("tax.add")}
        </button>
        <button type="button" disabled={rows.length === 0} onClick={() => void save()} className="rounded-xl bg-zinc-900 px-4 py-2 text-sm font-semibold text-white disabled:bg-zinc-300">
          {t("tax.save")}
        </button>
      </div>
      {status ? <p className="mt-2 text-sm text-zinc-500">{status}</p> : null}
    </section>
  );
}
