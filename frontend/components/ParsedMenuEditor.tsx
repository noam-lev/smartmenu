"use client";

import { useMemo, useRef, useState } from "react";
import { ChevronDown, ChevronUp, ImagePlus, Plus, Trash2, X } from "lucide-react";
import type { ParsedCategory, ParsedItem, ParsedMenu } from "../lib/superadminApi";

type Lang = "he" | "en";

const TEXT = {
  en: {
    summary: (c: number, i: number) => `${c} categories, ${i} items`,
    addCategory: "Category",
    addItem: "Add item",
    catOne: "Category name",
    itemOne: "Dish name",
    descOne: "Description (optional)",
    catEn: "Category (EN)",
    catHe: "(HE) קטגוריה",
    itemEn: "Item (EN)",
    itemHe: "(HE) פריט",
    descEn: "Description (EN)",
    descHe: "(HE) תיאור",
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
    catEn: "שם הקטגוריה באנגלית",
    catHe: "שם הקטגוריה בעברית",
    itemEn: "שם המנה באנגלית",
    itemHe: "שם המנה בעברית",
    descEn: "תיאור באנגלית (לא חובה)",
    descHe: "תיאור בעברית (לא חובה)",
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

function blankItem(): ParsedItem {
  return { name_he: "", name_en: "", description_he: null, description_en: null, base_price: 0, image_url: null };
}

function blankCategory(): ParsedCategory {
  return { name_he: "", name_en: "", items: [blankItem()] };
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
  t: (typeof TEXT)[Lang];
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
 * Editable list of parsed categories and items, shared by the superadmin and self-serve wizards.
 * Pass `onUploadImage` to enable per-dish photos; `lang="he"` for Hebrew labels.
 */
export default function ParsedMenuEditor({
  menu,
  onChange,
  onUploadImage,
  lang = "en",
  fields = "both",
  currencySymbol,
}: {
  menu: ParsedMenu;
  onChange: (menu: ParsedMenu) => void;
  onUploadImage?: (file: File) => Promise<string>;
  lang?: Lang;
  /** Which menu language(s) to edit. Single-language menus hide the other language's inputs. */
  fields?: "both" | Lang;
  currencySymbol?: string;
}) {
  const t = TEXT[lang];
  const showEn = fields !== "he";
  const showHe = fields !== "en";
  const single = fields !== "both";
  const [collapsed, setCollapsed] = useState<Record<number, boolean>>({});
  const [uploading, setUploading] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const totalItems = useMemo(() => menu.categories.reduce((s, c) => s + c.items.length, 0), [menu]);

  const setCategories = (categories: ParsedCategory[]) => onChange({ ...menu, categories });
  const updateCategory = (ci: number, fn: (c: ParsedCategory) => ParsedCategory) =>
    setCategories(menu.categories.map((c, i) => (i === ci ? fn(c) : c)));
  const updateItem = (ci: number, ii: number, fn: (it: ParsedItem) => ParsedItem) =>
    updateCategory(ci, (c) => ({ ...c, items: c.items.map((it, i) => (i === ii ? fn(it) : it)) }));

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
                  {showEn && <input
                    value={cat.name_en}
                    onChange={(e) => updateCategory(ci, (c) => ({ ...c, name_en: e.target.value }))}
                    placeholder={single ? t.catOne : t.catEn}
                    dir="ltr"
                    className={`${input} font-medium`}
                  />}
                  {showHe && <input
                    dir="rtl"
                    value={cat.name_he}
                    onChange={(e) => updateCategory(ci, (c) => ({ ...c, name_he: e.target.value }))}
                    placeholder={single ? t.catOne : t.catHe}
                    className={`${input} font-medium`}
                  />}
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
                          {showEn && <div className="space-y-1.5">
                            <input value={item.name_en} dir="ltr" onChange={(e) => updateItem(ci, ii, (it) => ({ ...it, name_en: e.target.value }))} placeholder={single ? t.itemOne : t.itemEn} className={`${input} font-semibold`} />
                            <input value={item.description_en ?? ""} dir="ltr" onChange={(e) => updateItem(ci, ii, (it) => ({ ...it, description_en: e.target.value || null }))} placeholder={single ? t.descOne : t.descEn} className={`${input} py-1.5 text-xs text-zinc-600`} />
                          </div>}
                          {showHe && <div className="space-y-1.5">
                            <input dir="rtl" value={item.name_he} onChange={(e) => updateItem(ci, ii, (it) => ({ ...it, name_he: e.target.value }))} placeholder={single ? t.itemOne : t.itemHe} className={`${input} font-semibold`} />
                            <input dir="rtl" value={item.description_he ?? ""} onChange={(e) => updateItem(ci, ii, (it) => ({ ...it, description_he: e.target.value || null }))} placeholder={single ? t.descOne : t.descHe} className={`${input} py-1.5 text-xs text-zinc-600`} />
                          </div>}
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
