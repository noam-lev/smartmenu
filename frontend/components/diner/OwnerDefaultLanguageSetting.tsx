"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { Locale } from "../../types/menu";
import { RestaurantLanguagesError, updateRestaurantLanguages } from "../../lib/menuApi";
import { LOCALE_CODES, localeNativeName } from "../../lib/locales";
import { getSupportedLocalesFromSettings } from "../../lib/supportedLocales";
import { isValidLocale } from "../../lib/tenantLocale";
import { getUiMessage, getUiTemplate } from "../../utils/i18n";

type OwnerDefaultLanguageSettingProps = {
  locale: Locale;
  restaurantSlug: string;
  settings: Record<string, unknown> | null | undefined;
  defaultLocale?: Locale | null;
  onSaved: (settings: Record<string, unknown>) => void;
};

/** Which languages the restaurant operates in: one default plus any others (plan-limited). */
export default function OwnerDefaultLanguageSetting({
  locale,
  restaurantSlug,
  settings,
  defaultLocale,
  onSaved,
}: OwnerDefaultLanguageSettingProps) {
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedFlash, setSavedFlash] = useState(false);

  const currentDefault = useMemo(() => {
    if (isValidLocale(defaultLocale)) {
      return defaultLocale;
    }
    const fromSettings = settings?.default_locale;
    if (typeof fromSettings === "string" && isValidLocale(fromSettings)) {
      return fromSettings;
    }
    return "en" as Locale;
  }, [defaultLocale, settings]);

  const currentLanguages = useMemo(
    () => getSupportedLocalesFromSettings(settings, currentDefault),
    [settings, currentDefault],
  );

  const [selectedDefault, setSelectedDefault] = useState<Locale>(currentDefault);
  const [selected, setSelected] = useState<Locale[]>(currentLanguages);

  useEffect(() => {
    setSelectedDefault(currentDefault);
    setSelected(currentLanguages);
  }, [currentDefault, currentLanguages]);

  const toggle = (code: Locale) => {
    if (code === selectedDefault) return; // the default is always on
    setSelected((prev) => (prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]));
  };

  const changeDefault = (code: Locale) => {
    setSelectedDefault(code);
    setSelected((prev) => (prev.includes(code) ? prev : [...prev, code]));
  };

  const handleSave = useCallback(async () => {
    setSaveError(null);
    setSavedFlash(false);
    setIsSaving(true);
    try {
      const ordered = [selectedDefault, ...selected.filter((c) => c !== selectedDefault)];
      const updated = await updateRestaurantLanguages(restaurantSlug, {
        defaultLocale: selectedDefault,
        supportedLocales: ordered,
      });
      onSaved(updated);
      setSavedFlash(true);
      window.setTimeout(() => setSavedFlash(false), 2000);
    } catch (error) {
      if (error instanceof RestaurantLanguagesError && error.code === "languages_limit") {
        setSaveError(
          getUiTemplate("ownerLanguagesLimit", locale, { count: String(error.limit ?? 2) }),
        );
      } else {
        setSaveError(
          error instanceof Error ? error.message : getUiMessage("failedToSaveChanges", locale),
        );
      }
    } finally {
      setIsSaving(false);
    }
  }, [locale, onSaved, restaurantSlug, selected, selectedDefault]);

  const isDirty =
    selectedDefault !== currentDefault ||
    selected.length !== currentLanguages.length ||
    selected.some((code) => !currentLanguages.includes(code));

  return (
    <div className="space-y-4 p-4">
      <div>
        <h3 className="text-sm font-semibold text-zinc-900">
          {getUiMessage("ownerSettingsDefaultLanguage", locale)}
        </h3>
        <p className="mt-1 text-xs text-zinc-500">
          {getUiMessage("ownerSettingsDefaultLanguageHint", locale)}
        </p>
      </div>

      <label className="block space-y-1.5">
        <span className="text-xs font-medium text-zinc-600">
          {getUiMessage("ownerSettingsDefaultLanguageLabel", locale)}
        </span>
        <select
          value={selectedDefault}
          onChange={(e) => {
            if (isValidLocale(e.target.value)) changeDefault(e.target.value);
          }}
          disabled={isSaving}
          className="w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 text-sm text-zinc-900 shadow-sm focus:border-zinc-500 focus:outline-none focus:ring-1 focus:ring-zinc-500"
        >
          {LOCALE_CODES.map((code) => (
            <option key={code} value={code}>
              {localeNativeName(code)}
            </option>
          ))}
        </select>
      </label>

      <fieldset className="space-y-2">
        <legend className="text-xs font-medium text-zinc-600">
          {getUiMessage("ownerLanguagesAlso", locale)}
        </legend>
        <p className="text-xs text-zinc-500">{getUiMessage("ownerLanguagesAlsoHint", locale)}</p>
        <div className="grid grid-cols-2 gap-2">
          {LOCALE_CODES.map((code) => {
            const isDefault = code === selectedDefault;
            return (
              <label
                key={code}
                className="flex min-h-[40px] items-center gap-2 rounded-xl border border-zinc-200 px-3 text-sm text-zinc-800"
              >
                <input
                  type="checkbox"
                  checked={selected.includes(code)}
                  disabled={isDefault || isSaving}
                  onChange={() => toggle(code)}
                />
                <span>{localeNativeName(code)}</span>
              </label>
            );
          })}
        </div>
      </fieldset>

      {saveError ? <p className="text-xs text-red-600">{saveError}</p> : null}
      {savedFlash ? (
        <p className="text-xs font-medium text-emerald-600">
          {getUiMessage("ownerSettingsSaved", locale)}
        </p>
      ) : null}

      <button
        type="button"
        onClick={() => void handleSave()}
        disabled={!isDirty || isSaving}
        className="w-full rounded-xl bg-zinc-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {isSaving ? getUiMessage("saving", locale) : getUiMessage("saveChanges", locale)}
      </button>
    </div>
  );
}
