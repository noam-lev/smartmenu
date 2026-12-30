import { describe, expect, it } from "vitest";
import { dinerSource } from "../../lib/dinerBeacon";

describe("diner source", () => {
  it("tells a table code, a printed code and a plain link apart", () => {
    expect(dinerSource("?table=4&src=qr")).toBe("table");
    expect(dinerSource("?src=qr")).toBe("qr");
    expect(dinerSource("?lang=he")).toBe("link");
  });
});
