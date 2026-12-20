"use client";

import { useCallback, useEffect, useState } from "react";
import type { Locale } from "../../types/menu";
import { currencyLabel, currencyOptions } from "../../lib/currencies";
import { updateRestaurantCurrency } from "../../lib/menuApi";
import { getUiMessage } from "../../utils/i18n";

type Props = {
  locale: Locale;
  restaurantSlug: string;
  currency: string;
  onSaved: (settings: Record<string, unknown>) => void;
};

/** The currency prices are shown in, for the whole restaurant. */
export default function OwnerCurrencySetting({ locale, restaurantSlug, currency, onSaved }: Props) {
  const [selected, setSelected] = useState(currency);
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedFlash, setSavedFlash] = useState(false);

  useEffect(() => setSelected(currency), [currency]);

  const handleSave = useCallback(async () => {
    setSaveError(null);
    setSavedFlash(false);
    setIsSaving(true);
    try {
      onSaved(await updateRestaurantCurrency(restaurantSlug, selected));
      setSavedFlash(true);
      window.setTimeout(() => setSavedFlash(false), 2000);
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : getUiMessage("failedToSaveChanges", locale));
    } finally {
      setIsSaving(false);
    }
  }, [locale, onSaved, restaurantSlug, selected]);

  return (
    <div className="space-y-4 p-4">
      <div>
        <h3 className="text-sm font-semibold text-zinc-900">{getUiMessage("ownerSettingsCurrency", locale)}</h3>
        <p className="mt-1 text-xs text-zinc-500">{getUiMessage("ownerSettingsCurrencyHint", locale)}</p>
      </div>
      <select
        value={selected}
        onChange={(e) => setSelected(e.target.value)}
        disabled={isSaving}
        className="w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 text-sm text-zinc-900 shadow-sm focus:border-zinc-500 focus:outline-none focus:ring-1 focus:ring-zinc-500"
      >
        {currencyOptions(currency).map((code) => (
          <option key={code} value={code}>
            {currencyLabel(code, locale)}
          </option>
        ))}
      </select>
      {saveError ? <p className="text-xs text-red-600">{saveError}</p> : null}
      {savedFlash ? (
        <p className="text-xs font-medium text-emerald-600">{getUiMessage("ownerSettingsSaved", locale)}</p>
      ) : null}
      <button
        type="button"
        onClick={() => void handleSave()}
        disabled={selected === currency || isSaving}
        className="w-full rounded-xl bg-zinc-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {isSaving ? getUiMessage("saving", locale) : getUiMessage("saveChanges", locale)}
      </button>
    </div>
  );
}
