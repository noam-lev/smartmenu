import { describe, expect, it } from "vitest";
import { dinerChannel, parseTableNumber } from "../../lib/ordering";

describe("diner ordering", () => {
  it("is view-only when nothing is switched on", () => {
    expect(dinerChannel(undefined, null)).toBeNull();
    expect(dinerChannel({ channels: [] }, 4)).toBeNull();
  });

  it("offers table ordering only from a table QR code", () => {
    expect(dinerChannel({ channels: ["table"] }, null)).toBeNull();
    expect(dinerChannel({ channels: ["table"] }, 4)).toBe("table");
  });

  it("prefers a named order without a table", () => {
    expect(dinerChannel({ channels: ["general", "named"] }, null)).toBe("named");
    expect(dinerChannel({ channels: ["general"] }, 4)).toBe("general");
  });

  it("reads only sane table numbers", () => {
    expect(parseTableNumber("?table=12")).toBe(12);
    for (const bad of ["", "?table=0", "?table=-1", "?table=1.5", "?table=abc", "?table=99999"]) {
      expect(parseTableNumber(bad)).toBeNull();
    }
  });
});
