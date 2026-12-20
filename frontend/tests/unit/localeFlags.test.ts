import { describe, expect, it } from "vitest";
import { localeFlagSrc } from "../../utils/i18n";

describe("localeFlagSrc", () => {
  it("inlines both flags as valid SVG data URIs (no network request, no lazy load)", () => {
    for (const locale of ["he", "en"] as const) {
      const src = localeFlagSrc[locale];
      expect(src.startsWith("data:image/svg+xml,")).toBe(true);
      const svg = decodeURIComponent(src.slice("data:image/svg+xml,".length));
      expect(svg.startsWith("<svg")).toBe(true);
      expect(svg.trim().endsWith("</svg>")).toBe(true);
    }
  });
});
