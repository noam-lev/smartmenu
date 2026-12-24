import { describe, expect, it } from "vitest";

import { itemCount, modifierLine } from "../../lib/ticket";

describe("kitchen ticket", () => {
  it("marks removals and additions differently", () => {
    expect(modifierLine("ללא בצל")).toBe("- ללא בצל");
    expect(modifierLine("No onion")).toBe("- No onion");
    expect(modifierLine("טחינה")).toBe("+ טחינה");
    expect(modifierLine("Nori")).toBe("+ Nori");
  });

  it("counts items, not lines", () => {
    expect(itemCount([{ quantity: 2 }, { quantity: 1 }])).toBe(3);
  });
});
