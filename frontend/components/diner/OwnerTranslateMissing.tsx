"use client";

import { useMemo, useState } from "react";
import type { Locale, MenuCategory } from "../../types/menu";
import { localeNativeName } from "../../lib/locales";
import { findMissingTexts, countMissing } from "../../lib/missingTranslations";
import { translateMissingTexts, updateCategory, updateMenuItem } from "../../lib/menuApi";
import { getUiMessage, getUiTemplate } from "../../utils/i18n";

type Props = {
  locale: Locale;
  restaurantSlug: string;
  categories: MenuCategory[];
  defaultLocale: Locale;
  languages: Locale[];
  onMenuChanged: () => Promise<void> | void;
};

/** Translate every category and dish that has no text in one chosen language yet (Pro and up). */
export default function OwnerTranslateMissing({
  locale,
  restaurantSlug,
  categories,
  defaultLocale,
  languages,
  onMenuChanged,
}: Props) {
  const targets = languages.filter((code) => code !== defaultLocale);
  const [chosen, setChosen] = useState<Locale | null>(null);
  const target = chosen && targets.includes(chosen) ? chosen : (targets[0] ?? null);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [doneCount, setDoneCount] = useState<number | null>(null);

  const missing = useMemo(
    () => (target ? findMissingTexts(categories, defaultLocale, target) : { categories: [], items: [] }),
    [categories, defaultLocale, target],
  );
  const count = countMissing(missing);

  const run = async () => {
    if (!target || count === 0) return;
    setIsBusy(true);
    setError(null);
    setDoneCount(null);
    try {
      const result = await translateMissingTexts(restaurantSlug, {
        target_locale: target,
        categories: missing.categories,
        items: missing.items,
      });
      const itemsById = new Map<string, MenuCategory["items"][number]>();
      for (const category of categories) for (const item of category.items) itemsById.set(item.id, item);
      for (const translated of result.categories) {
        await updateCategory(restaurantSlug, translated.id, { locale: target, name: translated.name });
      }
      for (const translated of result.items) {
        const item = itemsById.get(translated.id);
        const existing = item?.translations ?? {};
        const sizeNames = translated.sizes;
        // A dish listed only for its sizes keeps the name and description it already has.
        const named = Boolean(existing[target]?.name?.trim());
        await updateMenuItem(restaurantSlug, translated.id, {
          ...(named
            ? {}
            : {
                translations: {
                  ...existing,
                  [target]: { ...(existing[target] ?? {}), name: translated.name, description: translated.description },
                },
              }),
          ...(item && sizeNames
            ? {
                sizes: item.variants.map((v, i) => ({
                  id: v.id,
                  name: v.name,
                  price: v.price,
                  translations: {
                    ...(v.translations ?? {}),
                    [target]: { name: v.translations?.[target]?.name?.trim() || sizeNames[i] },
                  },
                })),
              }
            : {}),
        });
      }
      setDoneCount(result.categories.length + result.items.length);
      await onMenuChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : getUiMessage("failedToSaveChanges", locale));
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <div className="space-y-4 p-4">
      <div>
        <h3 className="text-sm font-semibold text-zinc-900">{getUiMessage("ownerSettingsTranslate", locale)}</h3>
        <p className="mt-1 text-xs text-zinc-500">{getUiMessage("ownerTranslateHint", locale)}</p>
      </div>
      {!target ? (
        <p className="text-sm text-zinc-600">{getUiMessage("ownerTranslateNoLanguages", locale)}</p>
      ) : (
        <>
          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-zinc-600">{getUiMessage("ownerTranslateLanguage", locale)}</span>
            <select
              value={target}
              onChange={(e) => {
                setChosen(e.target.value as Locale);
                setDoneCount(null);
              }}
              disabled={isBusy}
              className="w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 text-sm text-zinc-900 shadow-sm focus:border-zinc-500 focus:outline-none focus:ring-1 focus:ring-zinc-500"
            >
              {targets.map((code) => (
                <option key={code} value={code}>
                  {localeNativeName(code)}
                </option>
              ))}
            </select>
          </label>
          {count === 0 ? (
            <p className="text-sm text-zinc-600">{getUiMessage("ownerTranslateNothing", locale)}</p>
          ) : (
            <button
              type="button"
              onClick={() => void run()}
              disabled={isBusy}
              className="w-full rounded-xl bg-zinc-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-zinc-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isBusy ? getUiMessage("saving", locale) : getUiTemplate("ownerTranslateButton", locale, { count: String(count) })}
            </button>
          )}
        </>
      )}
      {error ? <p className="text-xs text-red-600">{error}</p> : null}
      {doneCount !== null ? (
        <p className="text-xs font-medium text-emerald-600">
          {getUiTemplate("ownerTranslateDone", locale, { count: String(doneCount) })}
        </p>
      ) : null}
    </div>
  );
}
