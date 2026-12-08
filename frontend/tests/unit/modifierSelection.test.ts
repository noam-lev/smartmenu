import { describe, expect, it } from "vitest";
import {
  buildInitialModifierSelection,
  buildSelectedModifiers,
  canAddItemToOrder,
  toggleCheckboxOption,
  toggleRadioOption,
} from "../../lib/modifierSelection";
import type { ModifierGroup } from "../../types/menu";

function group(over: Partial<ModifierGroup> & { id: string }): ModifierGroup {
  return {
    name: "Sauce",
    selection_mode: "single",
    min_select: 0,
    max_select: 1,
    sort_order: 0,
    options: [
      { id: "o1", name: "Tahini", price_delta: 3, is_default: false, is_available: true, sort_order: 0 },
      { id: "o2", name: "Amba", price_delta: 0, is_default: false, is_available: true, sort_order: 1 },
    ],
    ...over,
  } as ModifierGroup;
}

describe("modifier selection", () => {
  it("blocks adding to cart until a required group is satisfied", () => {
    const g = group({ id: "g", min_select: 1 });
    expect(canAddItemToOrder([g], { g: [] })).toBe(false);
    expect(canAddItemToOrder([g], { g: ["o1"] })).toBe(true);
  });

  it("enforces max_select for checkbox groups", () => {
    const g = group({ id: "g", selection_mode: "multi", max_select: 1 });
    const once = toggleCheckboxOption({}, g, "o1");
    expect(toggleCheckboxOption(once, g, "o2")).toEqual({ g: ["o1"] });
  });

  it("lets an optional radio be cleared but not a required one", () => {
    const optional = group({ id: "g", min_select: 0 });
    const required = group({ id: "g", min_select: 1 });
    expect(toggleRadioOption({ g: ["o1"] }, optional, "o1")).toEqual({ g: [] });
    expect(toggleRadioOption({ g: ["o1"] }, required, "o1")).toEqual({ g: ["o1"] });
  });

  it("preselects defaults, skipping unavailable options", () => {
    const g = group({
      id: "g",
      options: [
        { id: "o1", name: "A", price_delta: 0, is_default: true, is_available: false, sort_order: 0 },
        { id: "o2", name: "B", price_delta: 0, is_default: true, is_available: true, sort_order: 1 },
      ],
    });
    expect(buildInitialModifierSelection([g])).toEqual({ g: ["o2"] });
  });

  it("carries the option price delta into the cart selection", () => {
    const g = group({ id: "g" });
    const rows = buildSelectedModifiers([g], { g: ["o1", "missing"] });
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ optionId: "o1", priceDelta: 3 });
  });
});
