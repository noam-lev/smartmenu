import type { Locale, TranslationsMap } from "../types/menu";
import { API_BASE_URL } from "./apiBase";
import { getOwnerAuthHeaders } from "./menuApi";
import type { Schedule } from "./menuSchedule";

/** A menu as the management API returns it (decision 16 in PROJECT_CONTEXT.md). */
export type OwnerMenuRow = {
  id: string;
  name: string;
  slug: string;
  translations: TranslationsMap | null;
  kind: "rotation" | "parallel";
  sort_order: number;
  is_default: boolean;
  is_active: boolean;
  schedule: unknown | null;
  last_updated: string;
};

export type OwnerMenusList = {
  /** The restaurant's default language, and every language it operates in (default first). */
  default_locale: Locale;
  supported_locales: Locale[];
  restaurant_id: string;
  menus: OwnerMenuRow[];
  /** The plan includes several menus (Pro and up). */
  multi_menu: boolean;
  max_menus: number;
  can_add: boolean;
  /** IANA timezone the schedules are read in (default Asia/Jerusalem). */
  timezone: string;
};

/** Stable reason codes sent by the backend in `detail.code`. */
export type OwnerMenuErrorCode =
  | "menu_limit"
  | "slug_taken"
  | "menu_has_orders"
  | "default_menu_rules"
  | "invalid_default"
  | "invalid_spec"
  | "invalid_schedule"
  | "invalid_order"
  | "menu_not_found"
  | "forbidden_plan"
  | "unknown";

export class OwnerMenuError extends Error {
  constructor(
    readonly code: OwnerMenuErrorCode,
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "OwnerMenuError";
  }
}

type NamesInput = Partial<Record<Locale, string>>;

function menusUrl(restaurantSlug: string, ...rest: string[]): string {
  const tail = rest.map((part) => `/${encodeURIComponent(part)}`).join("");
  return `${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/menus${tail}`;
}

async function request<T>(url: string, init: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (response.ok) {
    return (await response.json()) as T;
  }
  let code: OwnerMenuErrorCode = "unknown";
  let message = `Request failed (${response.status})`;
  try {
    const body = (await response.json()) as { detail?: unknown };
    const detail = body.detail;
    if (typeof detail === "string") {
      message = detail;
      if (response.status === 403) code = "forbidden_plan";
    } else if (detail && typeof detail === "object") {
      const d = detail as { code?: string; message?: string };
      if (d.code) code = d.code as OwnerMenuErrorCode;
      if (d.message) message = d.message;
    }
  } catch {
    // keep the generic message
  }
  throw new OwnerMenuError(code, response.status, message);
}

export async function listOwnerMenus(restaurantSlug: string): Promise<OwnerMenusList> {
  return request<OwnerMenusList>(menusUrl(restaurantSlug), {
    headers: await getOwnerAuthHeaders(false),
  });
}

export async function setRestaurantTimezone(
  restaurantSlug: string,
  timezone: string,
): Promise<void> {
  await request<unknown>(`${API_BASE_URL}/api/owner/${encodeURIComponent(restaurantSlug)}/restaurant`, {
    method: "PATCH",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify({ timezone }),
  });
}

export async function createOwnerMenu(
  restaurantSlug: string,
  input: { names: NamesInput; kind: "rotation" | "parallel"; isActive?: boolean },
): Promise<OwnerMenuRow> {
  const data = await request<{ menu: OwnerMenuRow }>(menusUrl(restaurantSlug), {
    method: "POST",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify({
      translations: input.names,
      kind: input.kind,
      is_active: input.isActive ?? true,
    }),
  });
  return data.menu;
}

export async function patchOwnerMenu(
  restaurantSlug: string,
  menuSlug: string,
  patch: {
    names?: NamesInput;
    isActive?: boolean;
    /** `null` clears the hours. */
    schedule?: Schedule | null;
  },
): Promise<OwnerMenuRow> {
  const body: Record<string, unknown> = {};
  if (patch.names) body.translations = patch.names;
  if (patch.schedule !== undefined) body.schedule = patch.schedule;
  if (patch.isActive !== undefined) body.is_active = patch.isActive;
  const data = await request<{ menu: OwnerMenuRow }>(menusUrl(restaurantSlug, menuSlug), {
    method: "PATCH",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify(body),
  });
  return data.menu;
}

export async function reorderOwnerMenus(
  restaurantSlug: string,
  menuSlugs: string[],
): Promise<void> {
  await request<unknown>(menusUrl(restaurantSlug, "reorder"), {
    method: "PUT",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify({ menu_slugs: menuSlugs }),
  });
}

export async function setDefaultOwnerMenu(
  restaurantSlug: string,
  menuSlug: string,
): Promise<OwnerMenuRow> {
  const data = await request<{ menu: OwnerMenuRow }>(
    menusUrl(restaurantSlug, menuSlug, "default"),
    { method: "POST", headers: await getOwnerAuthHeaders(false) },
  );
  return data.menu;
}

export async function duplicateOwnerMenu(
  restaurantSlug: string,
  menuSlug: string,
  names: NamesInput,
): Promise<OwnerMenuRow> {
  const data = await request<{ menu: OwnerMenuRow }>(
    menusUrl(restaurantSlug, menuSlug, "duplicate"),
    {
      method: "POST",
      headers: await getOwnerAuthHeaders(true),
      body: JSON.stringify({ translations: names }),
    },
  );
  return data.menu;
}

export async function deleteOwnerMenu(restaurantSlug: string, menuSlug: string): Promise<void> {
  await request<unknown>(menusUrl(restaurantSlug, menuSlug), {
    method: "DELETE",
    headers: await getOwnerAuthHeaders(false),
  });
}

/** Admin URL that edits one menu (`/restaurants/<slug>/admin?menu=<menu>`); default menu = no query. */
export function adminMenuHref(
  restaurantSlug: string,
  menu: { slug: string; is_default?: boolean },
): string {
  const base = `/restaurants/${encodeURIComponent(restaurantSlug)}/admin`;
  return menu.is_default ? base : `${base}?menu=${encodeURIComponent(menu.slug)}`;
}
