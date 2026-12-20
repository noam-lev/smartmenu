"use client";

import { CURRENCY_CODES, currencyLabel } from "../../../lib/currencies";
import type { StepProps } from "./types";
import { useSuperadminLang } from "../../../context/SuperadminLangContext";

const CURRENCIES = CURRENCY_CODES.map((c) => ({ value: c, label: currencyLabel(c) }));

const LOCALES = [
  { value: "he", labelKey: "onb.settings.he" },
  { value: "en", labelKey: "onb.settings.en" },
] as const;

export default function StepSettings({ state, onChange }: StepProps) {
  const { t } = useSuperadminLang();
  return (
    <div className="space-y-5">
      <h2 className="text-lg font-semibold text-zinc-900">{t("onb.settings.title")}</h2>
      <p className="text-sm text-zinc-500">
        {t("onb.settings.sub")}
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-zinc-700">
            {t("onb.settings.currency")}
          </span>
          <select
            value={state.currency}
            onChange={(e) => onChange({ currency: e.target.value })}
            className="w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 text-sm text-zinc-800 outline-none ring-zinc-400 focus:ring-2"
          >
            {CURRENCIES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="mb-1.5 block text-sm font-medium text-zinc-700">
            {t("onb.settings.locale")}
          </span>
          <select
            value={state.defaultLocale}
            onChange={(e) => onChange({ defaultLocale: e.target.value })}
            className="w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 text-sm text-zinc-800 outline-none ring-zinc-400 focus:ring-2"
          >
            {LOCALES.map((l) => (
              <option key={l.value} value={l.value}>
                {t(l.labelKey)}
              </option>
            ))}
          </select>
        </label>
      </div>
    </div>
  );
}
