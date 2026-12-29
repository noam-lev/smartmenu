import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../../lib/menuApi", () => ({
  getOwnerAuthHeaders: async () => ({ Authorization: "Bearer t" }),
}));

import {
  OwnerMenuError,
  adminMenuHref,
  createOwnerMenu,
  deleteOwnerMenu,
  listOwnerMenus,
  reorderOwnerMenus,
} from "../../lib/ownerMenusApi";

const fetchMock = vi.fn();
vi.stubGlobal("fetch", fetchMock);

afterEach(() => fetchMock.mockReset());

function reply(status: number, body: unknown) {
  fetchMock.mockResolvedValueOnce({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  });
}

describe("adminMenuHref", () => {
  it("omits ?menu for the default menu and encodes other slugs", () => {
    expect(adminMenuHref("my-place", { slug: "main-menu", is_default: true })).toBe("/restaurants/my-place/admin");
    expect(adminMenuHref("my-place", { slug: "bar-menu", is_default: false })).toBe(
      "/restaurants/my-place/admin?menu=bar-menu",
    );
    expect(adminMenuHref("a b", { slug: "x" })).toBe("/restaurants/a%20b/admin?menu=x");
  });
});

describe("owner menus API", () => {
  it("lists menus with the plan flags", async () => {
    reply(200, { menus: [], multi_menu: false, max_menus: 1, can_add: false });
    const list = await listOwnerMenus("alpha");
    expect(list.multi_menu).toBe(false);
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/api\/owner\/alpha\/menus$/);
  });

  it("sends names and kind when creating", async () => {
    reply(201, { menu: { id: "1", slug: "bar" } });
    await createOwnerMenu("alpha", { names: { en: "Bar" }, kind: "parallel" });
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/owner\/alpha\/menus$/);
    expect(JSON.parse(init.body)).toEqual({ translations: { en: "Bar" }, kind: "parallel", is_active: true });
  });

  it("reads the stable error code from the backend", async () => {
    reply(409, { detail: { code: "menu_has_orders", message: "x" } });
    await expect(deleteOwnerMenu("alpha", "bar")).rejects.toMatchObject({
      code: "menu_has_orders",
      status: 409,
    });
  });

  it("maps a plain 403 detail to a plan error", async () => {
    reply(403, { detail: "Upgrade your plan to access: multi_menu" });
    const error = await createOwnerMenu("alpha", { names: { en: "x" }, kind: "parallel" }).catch((e) => e);
    expect(error).toBeInstanceOf(OwnerMenuError);
    expect(error.code).toBe("forbidden_plan");
  });

  it("sends slugs in order when reordering", async () => {
    reply(200, { success: true });
    await reorderOwnerMenus("alpha", ["b", "a"]);
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/menus\/reorder$/);
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toEqual({ menu_slugs: ["b", "a"] });
  });
});
