import { describe, expect, it } from "vitest";

import { EMPTY_COUPON, couponBody, randomCode } from "@/lib/couponForm";

describe("couponBody", () => {
  it("sends only what was filled", () => {
    expect(couponBody({ ...EMPTY_COUPON, name: " A ", code: "ABC", percent: "20" })).toEqual({
      name: "A",
      code: "ABC",
      type: "percentage",
      percent: 20,
      duration: "once",
      products: [],
    });
  });

  it("turns amounts into minor units and includes the expiry day", () => {
    const body = couponBody({
      ...EMPTY_COUPON, name: "A", code: "ABC", type: "fixed", ils: "19.9",
      duration: "repeating", months: "3", max: "5", ends: "2027-01-31",
    });
    expect(body.amounts).toEqual({ ils: 1990 });
    expect(body.duration_in_months).toBe(3);
    expect(body.max_redemptions).toBe(5);
    expect(new Date(body.ends_at!).getDate()).toBe(31);
  });

  it("makes a long alphanumeric code", () => {
    expect(randomCode()).toMatch(/^[A-Z2-9]{10}$/);
  });
});
