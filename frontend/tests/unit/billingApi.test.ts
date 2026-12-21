import { describe, expect, it } from "vitest";
import { billingState, parsePlanChoice, type BillingSummary } from "../../lib/billingApi";
import { billingMessages } from "../../lib/billingI18n";

const base: BillingSummary = {
  plan_tier: "free",
  status: "trialing",
  billing_interval: null,
  current_period_end: null,
  cancel_at_period_end: false,
  past_due: false,
  managed_by_provider: false,
  billing_enabled: true,
};

describe("parsePlanChoice", () => {
  it("accepts known plans and intervals", () => {
    expect(parsePlanChoice("pro", "year")).toEqual({ plan: "pro", interval: "year" });
  });
  it("ignores junk", () => {
    expect(parsePlanChoice("platinum", "weekly")).toEqual({ plan: null, interval: "month" });
    expect(parsePlanChoice(null, undefined)).toEqual({ plan: null, interval: "month" });
  });
});

describe("billingState", () => {
  it("free trial", () => expect(billingState(base)).toBe("trial"));
  it("ended trial", () => {
    expect(billingState({ ...base, status: "grace" })).toBe("trial_ended");
    expect(billingState({ ...base, status: "expired" })).toBe("trial_ended");
  });
  it("billing off", () => expect(billingState({ ...base, billing_enabled: false })).toBe("unavailable"));
  it("paid, canceling and past due", () => {
    const paid = { ...base, plan_tier: "pro", status: "active", managed_by_provider: true };
    expect(billingState(paid)).toBe("paid");
    expect(billingState({ ...paid, cancel_at_period_end: true })).toBe("paid_canceling");
    expect(billingState({ ...paid, past_due: true })).toBe("past_due");
  });
  it("plan set by hand", () => {
    expect(billingState({ ...base, plan_tier: "pro", status: "active" })).toBe("manual");
  });
});

describe("billingMessages", () => {
  it("has Hebrew and English with every state covered", () => {
    expect(Object.keys(billingMessages("he").state)).toEqual(Object.keys(billingMessages("en").state));
    expect(billingMessages("fr").nav).toBe(billingMessages("en").nav);
  });
});

import { formatPrice, pickCurrency } from "../../lib/billingApi";

describe("prices", () => {
  const both = { ils: 9900, usd: 2900 };
  it("shekels in Israel, dollars elsewhere", () => {
    expect(pickCurrency(both, "Asia/Jerusalem")).toBe("ils");
    expect(pickCurrency(both, "Europe/Paris")).toBe("usd");
  });
  it("falls back to whatever currency exists", () => {
    expect(pickCurrency({ ils: 9900 }, "Europe/Paris")).toBe("ils");
    expect(pickCurrency({}, "Asia/Jerusalem")).toBeNull();
    expect(pickCurrency(undefined, undefined)).toBeNull();
  });
  it("formats whole amounts without decimals", () => {
    expect(formatPrice(2900, "usd", "en")).toBe("$29");
    expect(formatPrice(2950, "usd", "en")).toBe("$29.50");
  });
});
