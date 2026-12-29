"use client";

import { useMemo, useRef, useState } from "react";
import { ChevronDown, ChevronUp, ImagePlus, Plus, Trash2, X } from "lucide-react";
import { isRtlCode, localeNativeName } from "../lib/locales";
import type { DraftCategory, DraftItem, DraftMenu, DraftSize } from "../lib/onboardingApi";
import { clearFlags, itemFlags } from "../lib/scanFlags";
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
    addSizes: "Several sizes",
    addSize: "Add size",
    size: "Size",
    small: "Small",
    large: "Large",
    removeSize: "Remove size",
    up: "Move up",
    down: "Move down",
    photo: "Add photo",
    removePhoto: "Remove photo",
    uploading: "Uploading…",
    collapse: "Collapse",
    expand: "Expand",
    toCheck: (n: number) => `${n} dish${n === 1 ? "" : "es"} to check`,
    next: "Show next",
    looksRight: "Looks right",
    openPhoto: (n: number) => `Photo ${n}`,
    flags: {
      price_missing: "No price found",
      price_unclear: "Check the price",
      price_outlier: "Unusual price for this section",
      name_unclear: "Check the name",
      single_read: "Check this dish: it was hard to read",
      duplicate: "Listed twice with different prices",
    },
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
    addSizes: "כמה גדלים",
    addSize: "הוספת גודל",
    size: "גודל",
    small: "קטן",
    large: "גדול",
    removeSize: "הסרת גודל",
    up: "הזזה למעלה",
    down: "הזזה למטה",
    photo: "הוספת תמונה",
    removePhoto: "הסרת תמונה",
    uploading: "מעלה…",
    collapse: "כיווץ",
    expand: "הרחבה",
    toCheck: (n: number) => `מנות לבדיקה: ${n}`,
    next: "לבאה",
    looksRight: "תקין",
    openPhoto: (n: number) => `תמונה ${n}`,
    flags: {
      price_missing: "לא נמצא מחיר",
      price_unclear: "בדקו את המחיר",
      price_outlier: "מחיר חריג לקטגוריה",
      name_unclear: "בדקו את השם",
      single_read: "בדקו את המנה, היא הייתה קשה לקריאה",
      duplicate: "מופיעה פעמיים במחירים שונים",
    },
  },
} as const;

function blankItem(): DraftItem {
  return { name: "", description: null, base_price: 0, image_url: null, translations: {} };
}

function blankCategory(): DraftCategory {
  return { name: "", translations: {}, items: [blankItem()] };
}

/** New sizes, keeping `base_price` at the cheapest; one size left is just the dish's price. */
function withSizes(item: DraftItem, sizes: DraftSize[]): DraftItem {
  if (sizes.length < 2) return { ...item, sizes: [], base_price: sizes[0]?.price ?? item.base_price };
  const priced = sizes.map((s) => s.price).filter((p) => p > 0);
  return { ...item, sizes, base_price: priced.length ? Math.min(...priced) : 0 };
}

/** "Small" / "Large" in the menu's language when we know the words, else left to type. */
function firstSizes(item: DraftItem, source: Locale): DraftSize[] {
  const words = source === "he" || source === "en" ? TEXT[source] : null;
  return [
    { name: words?.small ?? "", price: item.base_price, translations: {} },
    { name: words?.large ?? "", price: 0, translations: {} },
  ];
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
  sourceImages = [],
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
  /** The scanned menu photos, so a flagged dish can link to the one it came from. */
  sourceImages?: string[];
}) {
  const t = TEXT[lang];
  const single = languages.length === 1;
  const [collapsed, setCollapsed] = useState<Record<number, boolean>>({});
  const [uploading, setUploading] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const totalItems = useMemo(() => menu.categories.reduce((s, c) => s + c.items.length, 0), [menu]);

  const rows = useRef(new Map<string, HTMLDivElement>());
  const cursor = useRef(-1);
  const flagged = menu.categories.flatMap((c, ci) =>
    c.items.flatMap((it, ii) => (itemFlags(it).length ? [{ ci, key: `${ci}-${ii}` }] : [])),
  );
  function showNext() {
    cursor.current = (cursor.current + 1) % flagged.length;
    const { ci, key } = flagged[cursor.current];
    setCollapsed((c) => ({ ...c, [ci]: false }));
    // Wait for a collapsed category to open before scrolling to the row.
    setTimeout(() => rows.current.get(key)?.scrollIntoView({ behavior: "smooth", block: "center" }), 0);
  }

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
      {flagged.length > 0 && (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-amber-300 bg-amber-50 px-3 py-2">
          <p className="text-sm font-medium text-amber-900" role="status">{t.toCheck(flagged.length)}</p>
          <button type="button" onClick={showNext} className="rounded-lg border border-amber-400 px-3 py-1.5 text-xs font-medium text-amber-900">
            {t.next}
          </button>
        </div>
      )}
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
                      <div
                        key={`cat-${ci}-item-${ii}`}
                        ref={(el) => {
                          if (el) rows.current.set(`${ci}-${ii}`, el);
                          else rows.current.delete(`${ci}-${ii}`);
                        }}
                        className={itemFlags(item).length ? "bg-amber-50" : ""}
                      >
                      {itemFlags(item).length > 0 && (
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 pt-2 text-xs text-amber-900">
                          <span className="font-medium">{itemFlags(item).map((f) => t.flags[f]).join(" · ")}</span>
                          {item.page && sourceImages[item.page - 1] && (
                            <a href={sourceImages[item.page - 1]} target="_blank" rel="noreferrer" className="underline">
                              {t.openPhoto(item.page)}
                            </a>
                          )}
                          {item.base_price > 0 && (
                            <button type="button" onClick={() => updateItem(ci, ii, (it) => ({ ...it, flags: [] }))} className="rounded border border-amber-400 px-2 py-0.5 font-medium">
                              {t.looksRight}
                            </button>
                          )}
                        </div>
                      )}
                      <div className="flex items-start gap-2 px-3 py-3">
                        {onUploadImage && (
                          <Thumb
                            url={item.image_url}
                            busy={uploading === `${ci}-${ii}`}
                            t={t}
                            onPick={(f) => void pickImage(ci, ii, f)}
                            onClear={() => updateItem(ci, ii, (it) => ({ ...it, image_url: null }))}
                          />
                        )}
                        <div className="min-w-0 flex-1 space-y-2">
                        <div className={`grid min-w-0 gap-2 ${single ? "sm:grid-cols-[1fr_6rem]" : "sm:grid-cols-[1fr_1fr_6rem]"}`}>
                          {languages.map((code) => (
                            <div key={code} className="space-y-1.5">
                              <input
                                value={itemName(item, code)}
                                dir={isRtlCode(code) ? "rtl" : "ltr"}
                                onChange={(e) =>
                                  updateItem(ci, ii, (it) => {
                                    const next = setItemText(it, code, { name: e.target.value });
                                    return code === source ? clearFlags(next, "name") : next;
                                  })
                                }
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
                          {item.sizes?.length ? (
                            <div />
                          ) : (
                            <div className="space-y-1 sm:self-start">
                              <label className="flex items-center gap-1">
                                <span className="sr-only">{t.price}</span>
                                <input
                                  type="number"
                                  inputMode="decimal"
                                  step="0.01"
                                  min={0}
                                  dir="ltr"
                                  value={Number.isFinite(item.base_price) ? item.base_price : 0}
                                  onChange={(e) =>
                                    updateItem(ci, ii, (it) => clearFlags({ ...it, base_price: Number(e.target.value || 0) }, "price"))
                                  }
                                  className={`${input} font-semibold`}
                                />
                                {currencySymbol && <span className="text-sm text-zinc-500">{currencySymbol}</span>}
                              </label>
                              <button
                                type="button"
                                onClick={() => updateItem(ci, ii, (it) => withSizes(it, firstSizes(it, source)))}
                                className="whitespace-nowrap text-[11px] font-medium text-zinc-500 underline underline-offset-2 hover:text-zinc-900"
                              >
                                {t.addSizes}
                              </button>
                            </div>
                          )}
                        </div>
                        {item.sizes?.length ? (
                          <div className="space-y-1.5 border-s-2 border-zinc-200 ps-2">
                            {item.sizes.map((size, si) => {
                              const setSize = (patch: Partial<DraftSize>, field: "price" | "name" | null) =>
                                updateItem(ci, ii, (it) => {
                                  const next = withSizes(
                                    it,
                                    (it.sizes ?? []).map((s, i) => (i === si ? { ...s, ...patch } : s)),
                                  );
                                  return field ? clearFlags(next, field) : next;
                                });
                              return (
                                <div key={si} className="flex items-center gap-1.5">
                                  {languages.map((code) => (
                                    <input
                                      key={code}
                                      value={code === source ? size.name : size.translations[code]?.name ?? ""}
                                      dir={isRtlCode(code) ? "rtl" : "ltr"}
                                      onChange={(e) =>
                                        code === source
                                          ? setSize({ name: e.target.value }, null)
                                          : setSize({ translations: { ...size.translations, [code]: { name: e.target.value } } }, null)
                                      }
                                      placeholder={single ? t.size : `${t.size} (${localeNativeName(code)})`}
                                      aria-label={t.size}
                                      maxLength={100}
                                      className={`${input} min-w-0 py-1.5`}
                                    />
                                  ))}
                                  <input
                                    type="number"
                                    inputMode="decimal"
                                    step="0.01"
                                    min={0}
                                    dir="ltr"
                                    value={Number.isFinite(size.price) ? size.price : 0}
                                    onChange={(e) => setSize({ price: Number(e.target.value || 0) }, "price")}
                                    aria-label={t.price}
                                    className={`${input} !w-20 shrink-0 py-1.5 font-semibold`}
                                  />
                                  {currencySymbol && <span className="text-sm text-zinc-500">{currencySymbol}</span>}
                                  <button
                                    type="button"
                                    onClick={() => updateItem(ci, ii, (it) => withSizes(it, (it.sizes ?? []).filter((_, i) => i !== si)))}
                                    className={`${iconBtn} hover:bg-red-50 hover:text-red-600`}
                                    aria-label={t.removeSize}
                                  >
                                    <X className="h-3.5 w-3.5" />
                                  </button>
                                </div>
                              );
                            })}
                            {item.sizes.length < 12 && (
                              <button
                                type="button"
                                onClick={() => updateItem(ci, ii, (it) => withSizes(it, [...(it.sizes ?? []), { name: "", price: 0, translations: {} }]))}
                                className="flex items-center gap-1 text-xs font-medium text-zinc-600 hover:text-zinc-900"
                              >
                                <Plus className="h-3 w-3" /> {t.addSize}
                              </button>
                            )}
                          </div>
                        ) : null}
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
