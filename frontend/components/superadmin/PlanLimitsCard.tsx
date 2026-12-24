"use client";

import { useEffect, useState } from "react";

import {
  fetchPlanLimits,
  savePlanLimits,
  type PlanLimitsResponse,
} from "@/lib/superadminApi";
import { useSuperadminLang } from "@/context/SuperadminLangContext";

/** Edit the item/category/scan/translate limits per plan. Empty field = code default. */
export default function PlanLimitsCard() {
  const { t } = useSuperadminLang();
  const [data, setData] = useState<PlanLimitsResponse | null>(null);
  const [draft, setDraft] = useState<Record<string, Record<string, string>>>({});
  const [status, setStatus] = useState<string | null>(null);

  function load(res: PlanLimitsResponse) {
    setData(res);
    const next: Record<string, Record<string, string>> = {};
    for (const t of res.tiers) {
      next[t.tier] = {};
      for (const k of res.keys) next[t.tier][k] = String(t.values[k]);
    }
    setDraft(next);
  }

  useEffect(() => {
    fetchPlanLimits()
      .then(load)
      .catch((e: Error) => setStatus(e.message));
  }, []);

  // "Saved" leaves on its own; errors stay.
  const saved = t("limits.saved");
  useEffect(() => {
    if (status !== saved) return;
    const id = setTimeout(() => setStatus(null), 4000);
    return () => clearTimeout(id);
  }, [status, saved]);

  async function save() {
    if (!data) return;
    const body: Record<string, Record<string, number>> = {};
    for (const t of data.tiers) {
      for (const k of data.keys) {
        const n = Number(draft[t.tier]?.[k]);
        if (Number.isInteger(n) && n > 0 && n !== t.defaults[k]) {
          (body[t.tier] ??= {})[k] = n;
        }
      }
    }
    setStatus(null);
    try {
      load(await savePlanLimits(body));
      setStatus(t("limits.saved"));
    } catch (e) {
      setStatus((e as Error).message);
    }
  }

  return (
    <section className="w-full rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm sm:p-5">
      <h2 className="text-base font-semibold text-zinc-900">{t("limits.title")}</h2>
      <p className="mt-1 text-sm text-zinc-500">{t("limits.hint")}</p>
      {!data ? (
        <p className="mt-4 text-sm text-zinc-500">{status ?? t("shell.loading")}</p>
      ) : (
        <>
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {data.tiers.map((tier) => (
              <div key={tier.tier} className="rounded-xl border border-zinc-200 bg-zinc-50/60 p-3">
                <h3 className="mb-3 text-sm font-semibold text-zinc-900">
                  {t(`plan.${tier.tier}`) === `plan.${tier.tier}` ? tier.tier : t(`plan.${tier.tier}`)}
                </h3>
                <div className="grid gap-3 sm:grid-cols-2">
                  {data.keys.map((k) => (
                    <label key={k} className="block">
                      <span className="mb-1 block text-xs leading-snug text-zinc-600">
                        {t(`limits.${k}`) === `limits.${k}` ? k : t(`limits.${k}`)}
                      </span>
                      <input
                        type="number"
                        min={1}
                        dir="ltr"
                        className="w-full rounded-lg border border-zinc-300 bg-white px-2 py-1.5 text-sm"
                        value={draft[tier.tier]?.[k] ?? ""}
                        onChange={(e) =>
                          setDraft((d) => ({
                            ...d,
                            [tier.tier]: { ...d[tier.tier], [k]: e.target.value },
                          }))
                        }
                      />
                    </label>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <div className="mt-4 flex items-center gap-3">
            <button
              type="button"
              onClick={save}
              className="rounded-lg bg-zinc-900 px-4 py-2 text-sm font-medium text-white"
            >
              {t("limits.save")}
            </button>
            {status && <span className="text-sm text-zinc-600">{status}</span>}
          </div>
        </>
      )}
    </section>
  );
}
