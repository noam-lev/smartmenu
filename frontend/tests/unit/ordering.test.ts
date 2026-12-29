import { describe, expect, it } from "vitest";
import { dinerChannel, parseTableNumber, tableQuery } from "../../lib/ordering";

describe("diner ordering", () => {
  it("is view-only when nothing is switched on", () => {
    expect(dinerChannel(undefined, null)).toBeNull();
    expect(dinerChannel({ channels: [] }, 4)).toBeNull();
  });

  it("offers table ordering only from a table QR code", () => {
    expect(dinerChannel({ channels: ["table"] }, null)).toBeNull();
    expect(dinerChannel({ channels: ["table"] }, 4)).toBe("table");
  });

  it("asks for a name without a table", () => {
    expect(dinerChannel({ channels: ["table", "named"] }, null)).toBe("named");
    expect(dinerChannel({ channels: ["table", "named"] }, 4)).toBe("table");
  });

  it("reads only sane table numbers", () => {
    expect(parseTableNumber("?table=12")).toBe(12);
    for (const bad of ["", "?table=0", "?table=-1", "?table=1.5", "?table=abc", "?table=99999"]) {
      expect(parseTableNumber(bad)).toBeNull();
    }
  });
});

describe("tableQuery", () => {
  it("keeps the table on menu links", () => {
    expect(tableQuery(4)).toBe("?table=4");
    expect(tableQuery(null)).toBe("");
  });
});
