import type { OwnerRestaurant } from "../types/owner";
import type {
  FatMenuPayload,
  Locale,
  MenuCategory,
  MenuInfo,
  MenuItem,
  MenuItemPatch,
  SizeInput,
  SlimMenuPayload,
} from "../types/menu";
import {
  logMenuFetchFailure,
  MenuFetchError,
  parseApiErrorBody,
} from "./menuFetchError";
import { createClient as createSupabaseBrowserClient } from "../utils/supabase/client";
import { parseDietaryIcons } from "./dietaryIcons";
import { API_BASE_URL, buildApiUrl } from "./apiBase";
let supabaseClient: ReturnType<typeof createSupabaseBrowserClient> | null = null;

function getSupabaseClient() {
  if (!supabaseClient) {
    supabaseClient = createSupabaseBrowserClient();
  }
  return supabaseClient;
}

export async function getOwnerAuthHeaders(includeJsonContentType = true): Promise<HeadersInit> {
  const supabase = getSupabaseClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();
  const accessToken = session?.access_token;
  if (!accessToken) {
    throw new Error("Authentication required. Please log in.");
  }

  return {
    ...(includeJsonContentType ? { "Content-Type": "application/json" } : {}),
    Authorization: `Bearer ${accessToken}`,
  };
}

async function fetchMenuFromUrl(
  slug: string,
  url: string,
  init?: RequestInit,
): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (cause) {
    const error = new MenuFetchError({
      kind: "network",
      slug,
      url,
      message: cause instanceof Error ? cause.message : "Network request failed",
      cause,
    });
    logMenuFetchFailure(error);
    throw error;
  }

  if (!response.ok) {
    const body = await parseApiErrorBody(response);

    if (response.status === 404) {
      const error = new MenuFetchError({
        kind: "not_found",
        slug,
        url,
        status: response.status,
        code: body.code,
        detail: body.detail,
        message: body.detail ?? "Menu not found",
      });
      logMenuFetchFailure(error);
      throw error;
    }

    const error = new MenuFetchError({
      kind: "server",
      slug,
      url,
      status: response.status,
      code: body.code,
      detail: body.detail,
      message: body.detail ?? `Failed to load menu (${response.status})`,
    });
    logMenuFetchFailure(error);
    throw error;
  }

  return response;
}

/** Public diner menu — always slim; optional lang (server uses default_locale when omitted). */
export async function fetchDinerMenu(
  slug: string,
  lang?: Locale,
  menuSlug?: string | null,
): Promise<SlimMenuPayload> {
  const url = buildApiUrl(`/api/diner/menus/${encodeURIComponent(slug)}`, {
    lang,
    menu: menuSlug ?? undefined,
  });
  const response = await fetchMenuFromUrl(slug, url);
  return response.json() as Promise<SlimMenuPayload>;
}

/** The menu page as owners and waiters see it (hidden dishes included); null for anyone else. */
export async function fetchStaffMenu(
  slug: string,
  lang?: Locale,
  menuSlug?: string | null,
): Promise<SlimMenuPayload | null> {
  const url = buildApiUrl(`/api/owner/${encodeURIComponent(slug)}/staff-menu`, {
    lang,
    menu: menuSlug ?? undefined,
  });
  const response = await fetch(url, { headers: await getOwnerAuthHeaders(false) });
  return response.ok ? ((await response.json()) as SlimMenuPayload) : null;
}

/** Owner admin menu — full multilingual tree (requires auth). */
/** `menuSlug` omitted = the restaurant's default menu (never the schedule-selected one). */
export async function fetchOwnerMenu(
  slug: string,
  menuSlug?: string | null,
): Promise<FatMenuPayload> {
  const url = buildApiUrl(`/api/owner/${encodeURIComponent(slug)}/menu`, {
    menu: menuSlug ?? undefined,
  });
  const response = await fetchMenuFromUrl(slug, url, {
    headers: await getOwnerAuthHeaders(false),
  });
  return response.json() as Promise<FatMenuPayload>;
}

/** @deprecated Use fetchDinerMenu or fetchOwnerMenu. */
export async function fetchMenuBySlug(slug: string): Promise<FatMenuPayload> {
  return fetchOwnerMenu(slug);
}

export async function updateMenu(
  restaurantSlug: string,
  locale: Locale,
  data: { name?: string; translations?: Partial<Record<Locale, string>> },
  menuSlug?: string | null,
): Promise<Pick<MenuInfo, "id" | "name" | "slug" | "last_updated" | "translations">> {
  const response = await fetch(
    buildApiUrl(`/api/owner/${encodeURIComponent(restaurantSlug)}/menu`, {
      menu: menuSlug ?? undefined,
    }),
    {
      method: "PATCH",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify(
        data.translations
          ? { translations: data.translations }
          : { name: (data.name ?? "").trim(), locale },
      ),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to update menu (${response.status})`);
  }

  const payload = (await response.json()) as {
    menu?: Pick<MenuInfo, "id" | "name" | "slug" | "last_updated" | "translations">;
  };
  if (!payload.menu?.id) {
    throw new Error("Invalid response from server.");
  }

  return payload.menu;
}

export async function updateItemAvailability(
  restaurantSlug: string,
  itemId: string,
  isAvailable: boolean,
): Promise<void> {
  await updateMenuItem(restaurantSlug, itemId, { is_available: isAvailable });
}

export async function updateMenuItem(
  restaurantSlug: string,
  itemId: string,
  data: Partial<
    Pick<
      MenuItem,
      | "name"
      | "description"
      | "base_price"
      | "translations"
      | "is_available"
      | "is_visible"
      | "image_url"
      | "metadata"
    >
  > & { sizes?: SizeInput[] },
): Promise<void> {
  const body: Record<string, unknown> = {};

  if (data.name !== undefined) {
    body.name = data.name;
  }
  if (data.description !== undefined) {
    body.description = data.description;
  }
  if (data.base_price !== undefined) {
    body.base_price = data.base_price;
  }
  if (data.translations !== undefined) {
    body.translations = data.translations;
  }
  if (data.sizes !== undefined) {
    body.sizes = data.sizes;
  }
  if (data.is_available !== undefined) {
    body.is_available = data.is_available;
  }
  if (data.is_visible !== undefined) {
    body.is_visible = data.is_visible;
  }
  if (data.image_url !== undefined) {
    body.image_url = data.image_url;
  }
  if (data.metadata !== undefined) {
    body.dietary_icons = parseDietaryIcons(data.metadata);
  }

  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/items/${encodeURIComponent(itemId)}`,
    {
    method: "PATCH",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify(body),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to update item (${response.status})`);
  }
}

export type AutoTranslateMenuItemResult = {
  name: string;
  description: string;
  sizes?: string[];
};

export async function autoTranslateMenuItem(
  restaurantSlug: string,
  payload: {
    name: string;
    description: string;
    target_locale: Locale;
    sizes?: string[];
  },
): Promise<AutoTranslateMenuItemResult> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/translate`,
    {
      method: "POST",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify(payload),
    },
  );

  if (!response.ok) {
    const body = await parseApiErrorBody(response);
    throw new Error(body.detail ?? `Translation failed (${response.status})`);
  }

  return response.json() as Promise<AutoTranslateMenuItemResult>;
}

export type TranslateMissingResult = {
  categories: Array<{ id: string; name: string }>;
  items: Array<{ id: string; name: string; description: string; sizes?: string[] }>;
};

/** Translate texts that have no translation yet (Pro and up, daily cap). Nothing is saved by this call. */
export async function translateMissingTexts(
  restaurantSlug: string,
  payload: {
    target_locale: Locale;
    categories: Array<{ id: string; name: string }>;
    items: Array<{ id: string; name: string; description: string; sizes?: string[] }>;
  },
): Promise<TranslateMissingResult> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/translate-missing`,
    {
      method: "POST",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify(payload),
    },
  );
  if (!response.ok) {
    const body = await parseApiErrorBody(response);
    throw new Error(body.detail ?? `Translation failed (${response.status})`);
  }
  return response.json() as Promise<TranslateMissingResult>;
}

export async function uploadOwnerImage(
  restaurantSlug: string,
  file: File,
): Promise<string> {
  const form = new FormData();
  form.append("file", file);

  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/upload-image`,
    {
      method: "POST",
      headers: await getOwnerAuthHeaders(false),
      body: form,
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to upload image (${response.status})`);
  }

  const payload = (await response.json()) as { public_url?: string };
  if (!payload.public_url) {
    throw new Error("Upload succeeded but no public URL was returned.");
  }

  return payload.public_url;
}

export async function deleteOwnerImage(
  restaurantSlug: string,
  fileUrl: string,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/delete-image`,
    {
      method: "POST",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({ file_url: fileUrl }),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to delete image (${response.status})`);
  }
}

export async function updateRestaurantBannerUrl(
  restaurantSlug: string,
  bannerUrl: string | null,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/restaurant`,
    {
      method: "PATCH",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({ banner_url: bannerUrl }),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to update restaurant banner (${response.status})`);
  }
}

export async function updateRestaurantSocialLinks(
  restaurantSlug: string,
  socialLinks: Record<string, string | null>,
): Promise<Record<string, unknown>> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/restaurant`,
    {
      method: "PATCH",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({ social_links: socialLinks }),
    },
  );

  if (!response.ok) {
    let detail = `Failed to update social links (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (typeof body.detail === "string" && body.detail.trim()) {
        detail = body.detail;
      }
    } catch {
      // ignore parse errors
    }
    throw new Error(detail);
  }

  const data = (await response.json()) as {
    restaurant?: { settings?: Record<string, unknown> };
  };
  return data.restaurant?.settings ?? {};
}

export class RestaurantLanguagesError extends Error {
  constructor(
    readonly code: "languages_limit" | "unknown",
    message: string,
    readonly limit?: number,
  ) {
    super(message);
    this.name = "RestaurantLanguagesError";
  }
}

/** Save the restaurant's default language and the full list of languages it operates in. */
export async function updateRestaurantLanguages(
  restaurantSlug: string,
  input: { defaultLocale: Locale; supportedLocales: Locale[] },
): Promise<Record<string, unknown>> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/restaurant`,
    {
      method: "PATCH",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({
        default_locale: input.defaultLocale,
        supported_locales: input.supportedLocales,
      }),
    },
  );

  if (!response.ok) {
    let message = `Failed to update languages (${response.status})`;
    let code: "languages_limit" | "unknown" = "unknown";
    let limit: number | undefined;
    try {
      const body = (await response.json()) as {
        detail?: string | { code?: string; message?: string; limit?: number };
      };
      if (typeof body.detail === "string" && body.detail.trim()) {
        message = body.detail;
      } else if (body.detail && typeof body.detail === "object") {
        if (body.detail.code === "languages_limit") {
          code = "languages_limit";
          limit = body.detail.limit;
        }
        if (body.detail.message) message = body.detail.message;
      }
    } catch {
      // ignore parse errors
    }
    throw new RestaurantLanguagesError(code, message, limit);
  }

  const data = (await response.json()) as {
    restaurant?: { settings?: Record<string, unknown> };
  };
  return data.restaurant?.settings ?? {};
}

export async function updateRestaurantCurrency(
  restaurantSlug: string,
  currency: string,
): Promise<Record<string, unknown>> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/restaurant`,
    {
      method: "PATCH",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({ currency }),
    },
  );
  if (!response.ok) {
    throw new Error(`Failed to update currency (${response.status})`);
  }
  const data = (await response.json()) as {
    restaurant?: { settings?: Record<string, unknown> };
  };
  return data.restaurant?.settings ?? {};
}

export async function updateRestaurantQrLogoUrl(
  restaurantSlug: string,
  qrLogoUrl: string | null,
): Promise<Record<string, unknown>> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/restaurant`,
    {
      method: "PATCH",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({ qr_logo_url: qrLogoUrl }),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to update QR logo (${response.status})`);
  }

  const data = (await response.json()) as {
    restaurant?: { settings?: Record<string, unknown> };
  };
  return data.restaurant?.settings ?? {};
}

export async function fetchOwnerRestaurants(
  currentSlug?: string,
): Promise<OwnerRestaurant[]> {
  const url = buildApiUrl("/api/owner/me/restaurants", {
    current_slug: currentSlug,
  });
  const response = await fetch(url, {
    method: "GET",
    headers: await getOwnerAuthHeaders(false),
  });

  if (!response.ok) {
    if (response.status === 401) {
      return [];
    }
    throw new Error(`Failed to fetch owner restaurants (${response.status})`);
  }

  const data = (await response.json()) as { restaurants?: OwnerRestaurant[] };
  return data.restaurants ?? [];
}

export async function createMenuItem(
  restaurantSlug: string,
  categoryId: string,
  data: MenuItemPatch,
): Promise<MenuItem> {
  const name = typeof data.name === "string" ? data.name.trim() : "";
  if (!name) {
    throw new Error("Name is required.");
  }

  const rawPrice = data.base_price;
  const base_price =
    typeof rawPrice === "number" ? rawPrice : Number(rawPrice ?? NaN);
  if (!Number.isFinite(base_price) || base_price < 0) {
    throw new Error("Price must be a number greater than or equal to 0.");
  }

  const body: Record<string, unknown> = {
    name,
    base_price,
  };

  if (typeof data.description === "string" && data.description.trim().length > 0) {
    body.description = data.description.trim();
  }
  if (typeof data.image_url === "string") {
    body.image_url = data.image_url.trim();
  } else if (data.image_url === null) {
    body.image_url = null;
  }
  if (data.metadata !== undefined) {
    const icons = parseDietaryIcons(data.metadata);
    if (icons.length > 0) {
      body.dietary_icons = icons;
    }
  }
  if (data.translations && Object.keys(data.translations).length > 0) {
    body.translations = data.translations;
  }
  if (data.sizes?.length) {
    body.sizes = data.sizes;
  }

  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/categories/${encodeURIComponent(categoryId)}/items`,
    {
      method: "POST",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify(body),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to create item (${response.status})`);
  }

  const payload = (await response.json()) as { item?: MenuItem };
  if (!payload.item) {
    throw new Error("Invalid response from server.");
  }

  return payload.item;
}

export async function deleteMenuItem(
  restaurantSlug: string,
  itemId: string,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/items/${encodeURIComponent(itemId)}`,
    {
    method: "DELETE",
    headers: await getOwnerAuthHeaders(false),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to delete item (${response.status})`);
  }
}

/** Updates `translations[locale].custom_message` (and base `custom_message` when locale is the restaurant default). */
export async function updateUpsellRule(
  restaurantSlug: string,
  ruleId: string,
  locale: Locale,
  data: { message: string },
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/upsells/${encodeURIComponent(ruleId)}`,
    {
      method: "PATCH",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({
        message: data.message,
        locale,
      }),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to update upsell (${response.status})`);
  }
}

export async function createUpsellRule(
  restaurantSlug: string,
  triggerItemId: string,
  data: { offer_item_id: string; discount_price: number; custom_message?: string },
): Promise<void> {
  const body: Record<string, unknown> = {
    offer_item_id: data.offer_item_id,
    discount_price: data.discount_price,
  };
  if (data.custom_message !== undefined && data.custom_message.trim().length > 0) {
    body.custom_message = data.custom_message.trim();
  }

  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/items/${encodeURIComponent(triggerItemId)}/upsells`,
    {
      method: "POST",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify(body),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to create upsell (${response.status})`);
  }
}

export async function deleteUpsellRule(
  restaurantSlug: string,
  ruleId: string,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/upsells/${encodeURIComponent(ruleId)}`,
    {
      method: "DELETE",
      headers: await getOwnerAuthHeaders(false),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to delete upsell (${response.status})`);
  }
}

export async function createCategory(data: {
  restaurantSlug: string;
  name: string;
  locale: Locale;
  header_color?: string | null;
  menuSlug?: string | null;
}): Promise<MenuCategory> {
  const response = await fetch(
    buildApiUrl(`/api/owner/${encodeURIComponent(data.restaurantSlug)}/categories`, {
      menu: data.menuSlug ?? undefined,
    }),
    {
    method: "POST",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify({
      name: data.name.trim(),
      locale: data.locale,
      header_color: data.header_color ?? null,
    }),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to create category (${response.status})`);
  }

  const payload = (await response.json()) as {
    category?: Pick<
      MenuCategory,
      "id" | "name" | "sort_order" | "translations" | "header_color"
    >;
  };
  if (!payload.category?.id) {
    throw new Error("Invalid response from server.");
  }

  return {
    id: payload.category.id,
    name: payload.category.name,
    sort_order: payload.category.sort_order,
    header_color: payload.category.header_color ?? null,
    translations: payload.category.translations,
    items: [],
  };
}

export async function updateCategory(
  restaurantSlug: string,
  categoryId: string,
  data: {
    locale?: Locale;
    name?: string;
    header_color?: string | null;
  },
): Promise<
  Pick<MenuCategory, "id" | "name" | "sort_order" | "translations" | "header_color">
> {
  const body: Record<string, unknown> = {};
  if (data.name !== undefined) {
    body.name = data.name.trim();
  }
  if (data.locale !== undefined) {
    body.locale = data.locale;
  }
  if (data.header_color !== undefined) {
    body.header_color = data.header_color;
  }

  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/categories/${encodeURIComponent(categoryId)}`,
    {
      method: "PATCH",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify(body),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to update category (${response.status})`);
  }

  const payload = (await response.json()) as {
    category?: Pick<
      MenuCategory,
      "id" | "name" | "sort_order" | "translations" | "header_color"
    >;
  };
  if (!payload.category?.id) {
    throw new Error("Invalid response from server.");
  }

  return payload.category;
}

export async function deleteCategory(
  restaurantSlug: string,
  categoryId: string,
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/categories/${encodeURIComponent(categoryId)}`,
    {
      method: "DELETE",
      headers: await getOwnerAuthHeaders(false),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to delete category (${response.status})`);
  }
}

export async function reorderCategoryItems(
  restaurantSlug: string,
  categoryId: string,
  items: { id: string; sort_order: number }[],
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/categories/${encodeURIComponent(categoryId)}/items/reorder`,
    {
      method: "PATCH",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({
        items: items.map((row) => ({
          item_id: row.id,
          sort_order: row.sort_order,
        })),
      }),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to reorder items (${response.status})`);
  }
}

export async function reorderCategories(
  restaurantSlug: string,
  categoryIds: string[],
  menuSlug?: string | null,
): Promise<void> {
  const response = await fetch(
    buildApiUrl(`/api/owner/${encodeURIComponent(restaurantSlug)}/categories/reorder`, {
      menu: menuSlug ?? undefined,
    }),
    {
      method: "PUT",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({ category_ids: categoryIds }),
    },
  );

  if (!response.ok) {
    throw new Error(`Failed to reorder categories (${response.status})`);
  }
}
