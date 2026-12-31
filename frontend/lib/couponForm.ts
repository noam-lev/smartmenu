import type { NewCoupon } from "./superadminApi";

export type CouponForm = {
  name: string;
  code: string;
  type: "percentage" | "fixed";
  percent: string;
  usd: string;
  ils: string;
  duration: "once" | "forever" | "repeating";
  months: string;
  max: string;
  perCustomer: string;
  starts: string;
  ends: string;
  products: string[];
};

export const EMPTY_COUPON: CouponForm = {
  name: "",
  code: "",
  type: "percentage",
  percent: "",
  usd: "",
  ils: "",
  duration: "once",
  months: "",
  max: "",
  perCustomer: "",
  starts: "",
  ends: "",
  products: [],
};

// No 0/O or 1/I, so a code can be read out loud; long enough not to be guessed.
const ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";

export function randomCode(length = 10): string {
  const bytes = crypto.getRandomValues(new Uint8Array(length));
  return Array.from(bytes, (b) => ALPHABET[b % ALPHABET.length]).join("");
}

/** The request body. Dates are whole days in the browser's time zone; the expiry day is included. */
export function couponBody(form: CouponForm): NewCoupon {
  const body: NewCoupon = {
    name: form.name.trim(),
    code: form.code.trim(),
    type: form.type,
    duration: form.duration,
    products: form.products,
  };
  if (form.type === "percentage") {
    body.percent = Number(form.percent);
  } else {
    body.amounts = {};
    if (form.usd) body.amounts.usd = Math.round(Number(form.usd) * 100);
    if (form.ils) body.amounts.ils = Math.round(Number(form.ils) * 100);
  }
  if (form.duration === "repeating") body.duration_in_months = Number(form.months);
  if (form.max) body.max_redemptions = Number(form.max);
  if (form.perCustomer) body.max_redemptions_per_customer = Number(form.perCustomer);
  if (form.starts) body.starts_at = new Date(`${form.starts}T00:00:00`).toISOString();
  if (form.ends) body.ends_at = new Date(`${form.ends}T23:59:59`).toISOString();
  return body;
}
