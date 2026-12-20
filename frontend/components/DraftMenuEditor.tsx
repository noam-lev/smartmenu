"use client";

import { useMemo, useRef, useState } from "react";
import { ChevronDown, ChevronUp, ImagePlus, Plus, Trash2, X } from "lucide-react";
import { isRtlCode, localeNativeName } from "../lib/locales";
import type { DraftCategory, DraftItem, DraftMenu } from "../lib/onboardingApi";
import type { Locale } from "../types/menu";

type UiLang = "he" | "en";

const TEXT = {
  en: {
    summary: (c: number, i: number) => `${c} categories, ${i} items`,
    addCategory: "Category",
    addItem: "Add item",
    catOne: "Category name",
    itemOne: "Dish name",
    descOne: "Description (optional)",
    price: "Price",
    removeCategory: "Remove category",
    removeItem: "Remove item",
    up: "Move up",
    down: "Move down",
    photo: "Add photo",
    removePhoto: "Remove photo",
    uploading: "Uploading…",
    collapse: "Collapse",
    expand: "Expand",
  },
  he: {
    summary: (c: number, i: number) => `${c} קטגוריות, ${i} מנות`,
    addCategory: "קטגוריה",
    addItem: "הוספת מנה",
    catOne: "שם הקטגוריה",
    itemOne: "שם המנה",
    descOne: "תיאור (לא חובה)",
    price: "מחיר",
    removeCategory: "מחיקת קטגוריה",
    removeItem: "מחיקת מנה",
    up: "הזזה למעלה",
    down: "הזזה למטה",
    photo: "הוספת תמונה",
    removePhoto: "הסרת תמונה",
    uploading: "מעלה…",
    collapse: "כיווץ",
    expand: "הרחבה",
  },
} as const;

function blankItem(): DraftItem {
  return { name: "", description: null, base_price: 0, image_url: null, translations: {} };
}

function blankCategory(): DraftCategory {
  return { name: "", translations: {}, items: [blankItem()] };
}

function move<T>(list: T[], from: number, to: number): T[] {
  if (to < 0 || to >= list.length) return list;
  const next = [...list];
  const [x] = next.splice(from, 1);
  next.splice(to, 0, x);
  return next;
}

const input =
  "w-full rounded-lg border border-zinc-300 px-2.5 py-2 text-sm text-zinc-900 outline-none ring-zinc-400 focus:ring-2";
const iconBtn = "shrink-0 rounded p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700 disabled:opacity-30";

function Thumb({
  url,
  busy,
  t,
  onPick,
  onClear,
}: {
  url: string | null | undefined;
  busy: boolean;
  t: (typeof TEXT)[UiLang];
  onPick: (file: File) => void;
  onClear: () => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <div className="relative h-16 w-16 shrink-0">
      <input
        ref={ref}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) onPick(f);
        }}
      />
      {url ? (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={url} alt="" className="h-16 w-16 rounded-lg object-cover" />
          <button
            type="button"
            onClick={onClear}
            aria-label={t.removePhoto}
            className="absolute -right-1.5 -top-1.5 rounded-full bg-zinc-900 p-0.5 text-white"
          >
            <X className="h-3 w-3" />
          </button>
        </>
      ) : (
        <button
          type="button"
          onClick={() => ref.current?.click()}
          disabled={busy}
          className="flex h-16 w-16 flex-col items-center justify-center gap-0.5 rounded-lg border border-dashed border-zinc-300 text-[10px] text-zinc-500 hover:bg-zinc-50"
        >
          <ImagePlus className="h-4 w-4" />
          {busy ? t.uploading : t.photo}
        </button>
      )}
    </div>
  );
}

/**
 * The wizard's menu editor: one name/description input per menu language (the source language
 * first, then any added translations). The source text lives on the item, translations in
 * `translations[locale]`.
 */
export default function DraftMenuEditor({
  menu,
  onChange,
  onUploadImage,
  lang = "en",
  source,
  languages,
  currencySymbol,
}: {
  menu: DraftMenu;
  onChange: (menu: DraftMenu) => void;
  onUploadImage?: (file: File) => Promise<string>;
  /** The visitor's UI language (labels). */
  lang?: UiLang;
  /** The menu's source language (stored in `name` / `description`). */
  source: Locale;
  /** Every language to edit, source first. */
  languages: Locale[];
  currencySymbol?: string;
}) {
  const t = TEXT[lang];
  const single = languages.length === 1;
  const [collapsed, setCollapsed] = useState<Record<number, boolean>>({});
  const [uploading, setUploading] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const totalItems = useMemo(() => menu.categories.reduce((s, c) => s + c.items.length, 0), [menu]);

  const setCategories = (categories: DraftCategory[]) => onChange({ ...menu, categories });
  const updateCategory = (ci: number, fn: (c: DraftCategory) => DraftCategory) =>
    setCategories(menu.categories.map((c, i) => (i === ci ? fn(c) : c)));
  const updateItem = (ci: number, ii: number, fn: (it: DraftItem) => DraftItem) =>
    updateCategory(ci, (c) => ({ ...c, items: c.items.map((it, i) => (i === ii ? fn(it) : it)) }));

  const catName = (c: DraftCategory, code: Locale) => (code === source ? c.name : c.translations[code]?.name ?? "");
  const setCatName = (c: DraftCategory, code: Locale, value: string): DraftCategory =>
    code === source
      ? { ...c, name: value }
      : { ...c, translations: { ...c.translations, [code]: { name: value } } };
  const itemName = (it: DraftItem, code: Locale) => (code === source ? it.name : it.translations[code]?.name ?? "");
  const itemDesc = (it: DraftItem, code: Locale) =>
    code === source ? it.description ?? "" : it.translations[code]?.description ?? "";
  const setItemText = (it: DraftItem, code: Locale, patch: { name?: string; description?: string }): DraftItem => {
    if (code === source) {
      return {
        ...it,
        ...(patch.name !== undefined ? { name: patch.name } : {}),
        ...(patch.description !== undefined ? { description: patch.description || null } : {}),
      };
    }
    const current = it.translations[code] ?? { name: "", description: null };
    return {
      ...it,
      translations: {
        ...it.translations,
        [code]: {
          name: patch.name ?? current.name,
          description: patch.description !== undefined ? patch.description || null : current.description ?? null,
        },
      },
    };
  };

  async function pickImage(ci: number, ii: number, file: File) {
    if (!onUploadImage) return;
    const key = `${ci}-${ii}`;
    setUploading(key);
    setUploadError(null);
    try {
      const url = await onUploadImage(file);
      updateItem(ci, ii, (it) => ({ ...it, image_url: url }));
    } catch (e) {
      setUploadError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setUploading(null);
    }
  }

  return (
    <>
      <div className="flex items-center justify-between">
        <p className="text-sm text-zinc-600">{t.summary(menu.categories.length, totalItems)}</p>
        <button
          type="button"
          onClick={() => setCategories([...menu.categories, blankCategory()])}
          className="flex items-center gap-1 rounded-lg border border-zinc-300 px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
        >
          <Plus className="h-3.5 w-3.5" /> {t.addCategory}
        </button>
      </div>
      {uploadError && <p className="text-sm text-red-700">{uploadError}</p>}

      <div className="space-y-4">
        {menu.categories.map((cat, ci) => {
          const closed = collapsed[ci] ?? false;
          return (
            <div key={`cat-${ci}`} className="overflow-hidden rounded-xl border border-zinc-200">
              <header className="flex items-start gap-1 border-b border-zinc-200 bg-zinc-50 px-3 py-3">
                <button
                  type="button"
                  onClick={() => setCollapsed((c) => ({ ...c, [ci]: !closed }))}
                  className={iconBtn}
                  aria-label={closed ? t.expand : t.collapse}
                >
                  {closed ? <ChevronDown className="h-4 w-4" /> : <ChevronUp className="h-4 w-4" />}
                </button>
                <div className={`grid flex-1 gap-2 ${single ? "" : "sm:grid-cols-2"}`}>
                  {languages.map((code) => (
                    <input
                      key={code}
                      value={catName(cat, code)}
                      onChange={(e) => updateCategory(ci, (c) => setCatName(c, code, e.target.value))}
                      placeholder={single ? t.catOne : `${t.catOne} (${localeNativeName(code)})`}
                      dir={isRtlCode(code) ? "rtl" : "ltr"}
                      className={`${input} font-medium`}
                    />
                  ))}
                </div>
                <div className="flex shrink-0 flex-col sm:flex-row">
                  <button type="button" disabled={ci === 0} onClick={() => setCategories(move(menu.categories, ci, ci - 1))} className={iconBtn} aria-label={t.up}>
                    <ChevronUp className="h-4 w-4" />
                  </button>
                  <button type="button" disabled={ci === menu.categories.length - 1} onClick={() => setCategories(move(menu.categories, ci, ci + 1))} className={iconBtn} aria-label={t.down}>
                    <ChevronDown className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setCategories(menu.categories.filter((_, i) => i !== ci))}
                    className={`${iconBtn} hover:bg-red-50 hover:text-red-600`}
                    aria-label={t.removeCategory}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </header>

              {!closed && (
                <>
                  <div className="divide-y divide-zinc-100">
                    {cat.items.map((item, ii) => (
                      <div key={`cat-${ci}-item-${ii}`} className="flex items-start gap-2 px-3 py-3">
                        {onUploadImage && (
                          <Thumb
                            url={item.image_url}
                            busy={uploading === `${ci}-${ii}`}
                            t={t}
                            onPick={(f) => void pickImage(ci, ii, f)}
                            onClear={() => updateItem(ci, ii, (it) => ({ ...it, image_url: null }))}
                          />
                        )}
                        <div className={`grid min-w-0 flex-1 gap-2 ${single ? "sm:grid-cols-[1fr_6rem]" : "sm:grid-cols-[1fr_1fr_6rem]"}`}>
                          {languages.map((code) => (
                            <div key={code} className="space-y-1.5">
                              <input
                                value={itemName(item, code)}
                                dir={isRtlCode(code) ? "rtl" : "ltr"}
                                onChange={(e) => updateItem(ci, ii, (it) => setItemText(it, code, { name: e.target.value }))}
                                placeholder={single ? t.itemOne : `${t.itemOne} (${localeNativeName(code)})`}
                                className={`${input} font-semibold`}
                              />
                              <input
                                value={itemDesc(item, code)}
                                dir={isRtlCode(code) ? "rtl" : "ltr"}
                                onChange={(e) => updateItem(ci, ii, (it) => setItemText(it, code, { description: e.target.value }))}
                                placeholder={single ? t.descOne : `${t.descOne} (${localeNativeName(code)})`}
                                className={`${input} py-1.5 text-xs text-zinc-600`}
                              />
                            </div>
                          ))}
                          <label className="flex items-center gap-1 sm:self-start">
                            <span className="sr-only">{t.price}</span>
                            <input
                              type="number"
                              inputMode="decimal"
                              step="0.01"
                              min={0}
                              dir="ltr"
                              value={Number.isFinite(item.base_price) ? item.base_price : 0}
                              onChange={(e) => updateItem(ci, ii, (it) => ({ ...it, base_price: Number(e.target.value || 0) }))}
                              className={`${input} font-semibold`}
                            />
                            {currencySymbol && <span className="text-sm text-zinc-500">{currencySymbol}</span>}
                          </label>
                        </div>
                        <div className="flex shrink-0 flex-col">
                          <button type="button" disabled={ii === 0} onClick={() => updateCategory(ci, (c) => ({ ...c, items: move(c.items, ii, ii - 1) }))} className={iconBtn} aria-label={t.up}>
                            <ChevronUp className="h-3.5 w-3.5" />
                          </button>
                          <button type="button" disabled={ii === cat.items.length - 1} onClick={() => updateCategory(ci, (c) => ({ ...c, items: move(c.items, ii, ii + 1) }))} className={iconBtn} aria-label={t.down}>
                            <ChevronDown className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => updateCategory(ci, (c) => ({ ...c, items: c.items.filter((_, i) => i !== ii) }))}
                            className={`${iconBtn} hover:bg-red-50 hover:text-red-600`}
                            aria-label={t.removeItem}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="border-t border-zinc-100 px-4 py-2">
                    <button
                      type="button"
                      onClick={() => updateCategory(ci, (c) => ({ ...c, items: [...c.items, blankItem()] }))}
                      className="flex items-center gap-1 text-xs font-medium text-zinc-600 hover:text-zinc-900"
                    >
                      <Plus className="h-3 w-3" /> {t.addItem}
                    </button>
                  </div>
                </>
              )}
            </div>
          );
        })}
      </div>
    </>
  );
}
