import { expect, test } from "@playwright/test";

const MENU = {
  restaurant: {
    name: "Test Hummus",
    slug: "test-hummus",
    theme_color: "#111827",
    currency: "ILS",
    default_locale: "en",
    settings: { default_locale: "en", supported_locales: ["en", "he"] },
  },
  menu: {
    id: "m1",
    name: "Main",
    last_updated: "2026-01-01T00:00:00Z",
    categories: [
      {
        id: "c1",
        name: "Mains",
        sort_order: 0,
        items: [
          {
            id: "i1",
            name: "Hummus Plate",
            description: "Warm hummus with tahini",
            base_price: 42,
            is_available: true,
            sort_order: 0,
            image_url: null,
            variants: [],
            modifier_groups: [],
            upsell_rules: [],
          },
        ],
      },
    ],
  },
};

test.describe("login", () => {
  test("shows the login page", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "Admin Login" })).toBeVisible();
  });

  test("protected admin route redirects anonymous visitors to login with next", async ({ page }) => {
    await page.goto("/restaurants/test-hummus/admin");
    await expect(page).toHaveURL(/\/login\?next=%2Frestaurants%2Ftest-hummus%2Fadmin/);
  });
});

// The browser calls the API cross-origin, so mocked responses need CORS headers.
const CORS = { "access-control-allow-origin": "*" };

test.describe("diner menu", () => {
  test.beforeEach(async ({ page }) => {
    await page.route("**/api/diner/menus/**", (route) =>
      route.fulfill({ json: MENU, headers: CORS }),
    );
  });

  test("renders categories, items and prices from the API", async ({ page }) => {
    await page.goto("/restaurants/test-hummus/menus/main-menu");
    await expect(page.getByText("Hummus Plate")).toBeVisible();
    await expect(page.getByText("Mains").first()).toBeVisible();
    await expect(page.getByText("₪42").first()).toBeVisible();
  });

  test("old /<slug> links (printed QR codes) redirect to the menu and keep the query", async ({ page }) => {
    await page.goto("/test-hummus?table=7");
    await expect(page).toHaveURL(/\/restaurants\/test-hummus\/menus\/main-menu\?(.*&)?table=7/);
    await expect(page.getByText("Hummus Plate")).toBeVisible();
  });

  test("shows a friendly error when the restaurant does not exist", async ({ page }) => {
    await page.unroute("**/api/diner/menus/**");
    await page.route("**/api/diner/menus/**", (route) =>
      route.fulfill({
        status: 404,
        headers: CORS,
        json: { detail: "Restaurant not found", code: "RESTAURANT_NOT_FOUND" },
      }),
    );
    await page.goto("/nope");
    await expect(page.getByText(/doesn't exist|לא קיים/)).toBeVisible();
    await expect(page.getByText("Hummus Plate")).toHaveCount(0);
  });
});

test.describe("diner ordering", () => {
  test.beforeEach(async ({ context }) => {
    // The cookie banner sits over the cart bar until answered.
    await context.addInitScript(() => {
      localStorage.setItem("tafrito_consent", JSON.stringify({ v: 1, analytics: false, ts: Date.now() }));
    });
  });

  const serve = (page: import("@playwright/test").Page, channels: string[]) =>
    page.route("**/api/diner/menus/**", (route) =>
      route.fulfill({ json: { ...MENU, ordering: { channels, waiter_call: false } }, headers: CORS }),
    );

  test("a view-only restaurant shows no add button", async ({ page }) => {
    await serve(page, []);
    await page.goto("/restaurants/test-hummus/menus/main-menu?table=4");
    await page.getByText("Hummus Plate").click();
    await expect(page.getByRole("button", { name: /Add to order/ })).toHaveCount(0);
  });

  test("a table order is sent with ids only and its status is followed", async ({ page }) => {
    await serve(page, ["table"]);
    let sent: Record<string, unknown> | null = null;
    await page.route("**/api/diner/orders/test-hummus", async (route) => {
      if (route.request().method() === "OPTIONS") {
        return route.fulfill({ status: 204, headers: { ...CORS, "access-control-allow-headers": "*" } });
      }
      sent = route.request().postDataJSON();
      await route.fulfill({
        status: 201,
        headers: CORS,
        json: { order_token: "11111111-1111-1111-1111-111111111111", display_number: 5, status: "new", total: 42 },
      });
    });
    await page.route("**/api/diner/order-status/**", (route) =>
      route.fulfill({ headers: CORS, json: { display_number: 5, status: "in_progress", total: 42, currency: "ILS" } }),
    );

    await page.goto("/restaurants/test-hummus/menus/main-menu?table=4");
    await page.getByText("Hummus Plate").click();
    await page.getByRole("button", { name: /Add to order/ }).click();
    await page.getByRole("button", { name: /View Order/i }).click();
    await page.getByRole("button", { name: /Send order/ }).click();

    await expect(page.getByText("Order #5")).toBeVisible();
    await expect(page.getByText("Being prepared")).toBeVisible();
    await page.getByRole("button", { name: "Dismiss" }).click();
    await expect(page.getByText("Being prepared")).toBeHidden();
    expect(sent).toMatchObject({ channel: "table", table_number: 4, lines: [{ item_id: "i1", quantity: 1 }] });
    expect(JSON.stringify(sent)).not.toContain("price");
  });

  test("prices are final unless the owner turned tax on, and then the cart shows the total with it", async ({ page }) => {
    let tax: unknown;
    await page.route("**/api/diner/menus/**", (route) =>
      route.fulfill({
        headers: CORS,
        json: {
          ...MENU,
          restaurant: { ...MENU.restaurant, settings: { ...(tax ? { tax } : {}) } },
          ordering: { channels: ["table"], waiter_call: false },
        },
      }),
    );
    const cart = async () => {
      await page.goto("/restaurants/test-hummus/menus/main-menu?table=4");
      await page.getByText("Hummus Plate").click();
      await page.getByRole("button", { name: /Add to order/ }).click();
      await page.getByRole("button", { name: /View Order/i }).click();
      return page.getByRole("button", { name: /Send order/ });
    };

    await expect(await cart()).toHaveText("Send order₪42");
    await expect(page.getByText("VAT (18%)")).toHaveCount(0);

    tax = { mode: "exclusive", rate: 18, label: "VAT" };
    await page.evaluate(() => sessionStorage.clear());
    await page.evaluate(() => {
      for (const key of Object.keys(localStorage)) if (key !== "tafrito_consent") localStorage.removeItem(key);
    });
    await expect(await cart()).toContainText("₪49.56");
    await expect(page.getByText("VAT (18%)")).toBeVisible();
  });
});
