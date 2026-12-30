import type { Locale, MenuCategory, MenuItem } from "../types/menu";

export type MissingTexts = {
  categories: Array<{ id: string; name: string }>;
  items: Array<{ id: string; name: string; description: string; sizes?: string[] }>;
};

/** The text in the restaurant's default language (translations first, then the plain column). */
function sourceName(entry: { name: string; translations?: MenuItem["translations"] }, defaultLocale: Locale): string {
  return (entry.translations?.[defaultLocale]?.name ?? entry.name ?? "").trim();
}

/** Categories and dishes that have a default-language name but no name in `target` yet. */
export function findMissingTexts(
  categories: MenuCategory[],
  defaultLocale: Locale,
  target: Locale,
): MissingTexts {
  const out: MissingTexts = { categories: [], items: [] };
  for (const category of categories) {
    const name = sourceName(category, defaultLocale);
    if (name && !category.translations?.[target]?.name?.trim()) {
      out.categories.push({ id: category.id, name });
    }
    for (const item of category.items) {
      const itemName = sourceName(item, defaultLocale);
      const variants = item.variants ?? [];
      const sizesMissing = variants.length > 1 && variants.some((v) => !v.translations?.[target]?.name?.trim());
      if (itemName && (sizesMissing || !item.translations?.[target]?.name?.trim())) {
        out.items.push({
          id: item.id,
          name: itemName,
          description: (item.translations?.[defaultLocale]?.description ?? item.description ?? "").trim(),
          ...(sizesMissing ? { sizes: variants.map((v) => v.name) } : {}),
        });
      }
    }
  }
  return out;
}

export function countMissing(missing: MissingTexts): number {
  return missing.categories.length + missing.items.length;
}
