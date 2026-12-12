"use client";

import { useMemo } from "react";
import { Trash2, Plus } from "lucide-react";
import type {
  ParsedCategory,
  ParsedItem,
  ParsedMenu,
} from "../lib/superadminApi";

function blankItem(): ParsedItem {
  return {
    name_he: "",
    name_en: "",
    description_he: null,
    description_en: null,
    base_price: 0,
  };
}

function blankCategory(): ParsedCategory {
  return { name_he: "", name_en: "", items: [blankItem()] };
}

/** Editable list of parsed categories and items. Shared by the superadmin and self-serve wizards. */
export default function ParsedMenuEditor({
  menu,
  onChange,
}: {
  menu: ParsedMenu;
  onChange: (menu: ParsedMenu) => void;
}) {
  const totalItems = useMemo(
    () => menu.categories.reduce((s, c) => s + c.items.length, 0),
    [menu],
  );

  const updateMenu = (updater: (m: ParsedMenu) => ParsedMenu) => {
    onChange(updater(menu));
  };

  const updateCategory = (
    catIdx: number,
    updater: (c: ParsedCategory) => ParsedCategory,
  ) => {
    updateMenu((m) => ({
      ...m,
      categories: m.categories.map((c, i) =>
        i === catIdx ? updater(c) : c,
      ),
    }));
  };

  const updateItem = (
    catIdx: number,
    itemIdx: number,
    updater: (item: ParsedItem) => ParsedItem,
  ) => {
    updateCategory(catIdx, (c) => ({
      ...c,
      items: c.items.map((item, i) =>
        i === itemIdx ? updater(item) : item,
      ),
    }));
  };

  const removeCategory = (catIdx: number) => {
    updateMenu((m) => ({
      ...m,
      categories: m.categories.filter((_, i) => i !== catIdx),
    }));
  };

  const removeItem = (catIdx: number, itemIdx: number) => {
    updateCategory(catIdx, (c) => ({
      ...c,
      items: c.items.filter((_, i) => i !== itemIdx),
    }));
  };

  const addCategory = () => {
    updateMenu((m) => ({
      ...m,
      categories: [...m.categories, blankCategory()],
    }));
  };

  const addItem = (catIdx: number) => {
    updateCategory(catIdx, (c) => ({
      ...c,
      items: [...c.items, blankItem()],
    }));
  };

  return (
    <>
        <div className="flex items-center justify-between">
          <p className="text-sm text-zinc-600">
            {menu.categories.length} categories, {totalItems} items
          </p>
          <button
            type="button"
            onClick={addCategory}
            className="flex items-center gap-1 rounded-lg border border-zinc-300 px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
          >
            <Plus className="h-3.5 w-3.5" /> Category
          </button>
        </div>

        <div className="space-y-4">
          {menu.categories.map((cat, catIdx) => (
            <div
              key={`cat-${catIdx}`}
              className="overflow-hidden rounded-xl border border-zinc-200"
            >
              <header className="flex items-start justify-between gap-2 border-b border-zinc-200 bg-zinc-50 px-4 py-3">
                <div className="grid flex-1 gap-2 sm:grid-cols-2">
                  <input
                    value={cat.name_en}
                    onChange={(e) =>
                      updateCategory(catIdx, (c) => ({
                        ...c,
                        name_en: e.target.value,
                      }))
                    }
                    placeholder="Category (EN)"
                    className="rounded-lg border border-zinc-300 px-2.5 py-2 text-sm font-medium text-zinc-900 outline-none ring-zinc-400 focus:ring-2"
                  />
                  <input
                    dir="rtl"
                    value={cat.name_he}
                    onChange={(e) =>
                      updateCategory(catIdx, (c) => ({
                        ...c,
                        name_he: e.target.value,
                      }))
                    }
                    placeholder="(HE) קטגוריה"
                    className="rounded-lg border border-zinc-300 px-2.5 py-2 text-sm font-medium text-zinc-900 outline-none ring-zinc-400 focus:ring-2 sm:text-right"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => removeCategory(catIdx)}
                  className="mt-1 shrink-0 rounded p-1 text-zinc-400 hover:bg-red-50 hover:text-red-600"
                  aria-label="Remove category"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </header>

              <div className="divide-y divide-zinc-100">
                {cat.items.map((item, itemIdx) => (
                  <div
                    key={`cat-${catIdx}-item-${itemIdx}`}
                    className="flex items-start gap-2 px-4 py-3"
                  >
                    <div className="grid flex-1 gap-2 sm:grid-cols-[1fr_1fr_5rem]">
                      <div className="space-y-1.5">
                        <input
                          value={item.name_en}
                          onChange={(e) =>
                            updateItem(catIdx, itemIdx, (it) => ({
                              ...it,
                              name_en: e.target.value,
                            }))
                          }
                          placeholder="Item (EN)"
                          className="w-full rounded-lg border border-zinc-300 px-2.5 py-2 text-sm font-semibold text-zinc-900 outline-none ring-zinc-400 focus:ring-2"
                        />
                        <input
                          value={item.description_en ?? ""}
                          onChange={(e) =>
                            updateItem(catIdx, itemIdx, (it) => ({
                              ...it,
                              description_en: e.target.value || null,
                            }))
                          }
                          placeholder="Description (EN)"
                          className="w-full rounded-lg border border-zinc-300 px-2.5 py-1.5 text-xs text-zinc-600 outline-none ring-zinc-400 focus:ring-2"
                        />
                      </div>
                      <div className="space-y-1.5" dir="rtl">
                        <input
                          value={item.name_he}
                          onChange={(e) =>
                            updateItem(catIdx, itemIdx, (it) => ({
                              ...it,
                              name_he: e.target.value,
                            }))
                          }
                          placeholder="(HE) פריט"
                          className="w-full rounded-lg border border-zinc-300 px-2.5 py-2 text-sm font-semibold text-zinc-900 outline-none ring-zinc-400 focus:ring-2 sm:text-right"
                        />
                        <input
                          dir="rtl"
                          value={item.description_he ?? ""}
                          onChange={(e) =>
                            updateItem(catIdx, itemIdx, (it) => ({
                              ...it,
                              description_he: e.target.value || null,
                            }))
                          }
                          placeholder="(HE) תיאור"
                          className="w-full rounded-lg border border-zinc-300 px-2.5 py-1.5 text-xs text-zinc-600 outline-none ring-zinc-400 focus:ring-2 sm:text-right"
                        />
                      </div>
                      <label className="sm:self-center">
                        <span className="sr-only">Price</span>
                        <input
                          type="number"
                          step="0.01"
                          min={0}
                          value={
                            Number.isFinite(item.base_price)
                              ? item.base_price
                              : 0
                          }
                          onChange={(e) =>
                            updateItem(catIdx, itemIdx, (it) => ({
                              ...it,
                              base_price: Number(e.target.value || 0),
                            }))
                          }
                          className="w-full rounded-lg border border-zinc-300 px-2.5 py-2 text-sm font-semibold text-zinc-900 outline-none ring-zinc-400 focus:ring-2"
                        />
                      </label>
                    </div>
                    <button
                      type="button"
                      onClick={() => removeItem(catIdx, itemIdx)}
                      className="mt-1 shrink-0 rounded p-1 text-zinc-400 hover:bg-red-50 hover:text-red-600"
                      aria-label="Remove item"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>

              <div className="border-t border-zinc-100 px-4 py-2">
                <button
                  type="button"
                  onClick={() => addItem(catIdx)}
                  className="flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-zinc-800"
                >
                  <Plus className="h-3 w-3" /> Add item
                </button>
              </div>
            </div>
          ))}
        </div>
    </>
  );
}
