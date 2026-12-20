"use client";

import type { StepProps } from "./types";
import { useSuperadminLang } from "../../../context/SuperadminLangContext";

const PLAN_TIERS = [
  { value: "free", labelKey: "plan.free" },
  { value: "starter", labelKey: "plan.starter" },
  { value: "pro", labelKey: "plan.pro" },
  { value: "enterprise", labelKey: "plan.enterprise" },
] as const;

export default function StepOwnerPlan({ state, onChange }: StepProps) {
  const { t } = useSuperadminLang();
  return (
    <div className="space-y-5">
      <h2 className="text-lg font-semibold text-zinc-900">{t("onb.owner.title")}</h2>
      <p className="text-sm text-zinc-500">
        {t("onb.owner.sub")}
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-zinc-700">
            {t("onb.owner.email")}
          </span>
          <input
            type="email"
            value={state.ownerEmail}
            onChange={(e) => onChange({ ownerEmail: e.target.value })}
            placeholder="owner@example.com"
            className="w-full rounded-xl border border-zinc-300 px-3 py-2.5 text-sm text-zinc-800 outline-none ring-zinc-400 focus:ring-2"
          />
          <span className="mt-1 block text-xs text-zinc-400">
            {t("onb.owner.emailHint")}
          </span>
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-zinc-700">
            {t("onb.owner.tier")}
          </span>
          <select
            value={state.planTier}
            onChange={(e) => onChange({ planTier: e.target.value })}
            className="w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 text-sm text-zinc-800 outline-none ring-zinc-400 focus:ring-2"
          >
            {PLAN_TIERS.map((p) => (
              <option key={p.value} value={p.value}>
                {t(p.labelKey)}
              </option>
            ))}
          </select>
        </label>
      </div>
    </div>
  );
}
