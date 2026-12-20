"use client";

import { useEffect, useState } from "react";

import {
  fetchPlanLimits,
  savePlanLimits,
  type PlanLimitsResponse,
} from "@/lib/superadminApi";

const LABELS: Record<string, string> = {
  max_items: "Items per restaurant",
  max_categories: "Categories per restaurant",
  max_scans: "Menu scans (free: total, paid: per day)",
  max_translations: "Auto-translated texts per day (per restaurant)",
};

/** Small side card: edit the item/category/scan limits per plan. Empty field = code default. */
export default function PlanLimitsCard() {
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
    try {
      load(await savePlanLimits(body));
      setStatus("Saved");
    } catch (e) {
      setStatus((e as Error).message);
    }
  }

  return (
    <aside className="w-full max-w-sm rounded-lg border border-zinc-200 bg-white p-3 text-sm">
      <h2 className="font-semibold text-zinc-900">Plan limits</h2>
      {!data ? (
        <p className="mt-2 text-zinc-500">{status ?? "Loading…"}</p>
      ) : (
        <>
          <table className="mt-2 w-full">
            <thead>
              <tr className="text-left text-xs text-zinc-500">
                <th className="font-normal">Plan</th>
                {data.keys.map((k) => (
                  <th key={k} className="font-normal">
                    {LABELS[k] ?? k}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.tiers.map((t) => (
                <tr key={t.tier}>
                  <td className="py-1 capitalize">{t.tier}</td>
                  {data.keys.map((k) => (
                    <td key={k} className="py-1 pr-1">
                      <input
                        type="number"
                        min={1}
                        className="w-20 rounded border border-zinc-300 px-1 py-0.5"
                        value={draft[t.tier]?.[k] ?? ""}
                        onChange={(e) =>
                          setDraft((d) => ({
                            ...d,
                            [t.tier]: { ...d[t.tier], [k]: e.target.value },
                          }))
                        }
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-2 flex items-center gap-2">
            <button
              type="button"
              onClick={save}
              className="rounded bg-zinc-900 px-3 py-1 text-white"
            >
              Save
            </button>
            {status && <span className="text-xs text-zinc-600">{status}</span>}
          </div>
        </>
      )}
    </aside>
  );
}
