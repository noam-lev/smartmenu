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
    await expect(page).toHaveURL(/\/login\?next=%2Ftest-hummus%2Fadmin/);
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
