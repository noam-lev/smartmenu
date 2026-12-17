import { describe, expect, it } from "vitest";
import { START_TEXT } from "../../lib/startI18n";

function strings(v: unknown): string[] {
  if (typeof v === "string") return [v];
  if (typeof v === "function") return strings((v as (...a: unknown[]) => unknown)(3, true));
  if (Array.isArray(v)) return v.flatMap(strings);
  if (v && typeof v === "object") return Object.values(v).flatMap(strings);
  return [];
}

describe("start wizard dictionaries", () => {
  it("has the same keys in English and Hebrew", () => {
    expect(Object.keys(START_TEXT.he).sort()).toEqual(Object.keys(START_TEXT.en).sort());
    expect(Object.keys(START_TEXT.he.errors).sort()).toEqual(Object.keys(START_TEXT.en.errors).sort());
  });

  it("never shows Hebrew in English", () => {
    const hebrew = strings(START_TEXT.en).filter((s) => /[\u0590-\u05FF]/.test(s));
    expect(hebrew).toEqual([]);
  });
});
