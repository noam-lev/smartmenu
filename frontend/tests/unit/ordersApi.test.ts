import { describe, expect, it } from "vitest";

import { toRequestLines } from "../../lib/ordersApi";
import type { CartLine } from "../../lib/cart";
import { useCartStore } from "../../store/cartStore";

const line: CartLine = {
  lineId: "l1", menuItemId: "item", variantId: "", quantity: 2, configKey: "k", unitPrice: 10,
  name: "Hummus", addedAt: "2026-01-01T00:00:00Z",
  selections: [{ groupId: "g", optionId: "o", groupName: "", optionName: "", priceDelta: 0 }],
} as CartLine;

describe("toRequestLines", () => {
  it("sends ids and quantities only, never prices", () => {
    expect(toRequestLines([line])).toEqual([{ item_id: "item", quantity: 2, option_ids: ["o"] }]);
  });

  it("marks upsell lines", () => {
    expect(toRequestLines([{ ...line, variantId: "v", upsell: true }])[0]).toMatchObject({
      variant_id: "v",
      upsell: true,
    });
  });

  it("keeps a discounted upsell apart from the same dish at full price", () => {
    const add = useCartStore.getState().addSelection;
    add({ restaurantSlug: "s", itemId: "item", name: "Fries", quantity: 1, displayUnitPrice: 12 });
    add({ restaurantSlug: "s", itemId: "item", name: "Fries", quantity: 1, displayUnitPrice: 8, upsell: true });
    expect(useCartStore.getState().cartsByRestaurant.s.lines.map((l: CartLine) => l.unitPrice)).toEqual([12, 8]);
  });
});
