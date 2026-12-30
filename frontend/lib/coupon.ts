const KEY = "tafrito_code";
const VALID = /^[A-Za-z0-9_-]{1,64}$/;

/** Remember a coupon from a marketing link (?code=SPRING) until it is used at checkout. */
export function captureCoupon(search: string): void {
  const code = new URLSearchParams(search).get("code");
  if (code && VALID.test(code)) localStorage.setItem(KEY, code);
}

export function storedCoupon(): string | null {
  const code = localStorage.getItem(KEY);
  return code && VALID.test(code) ? code : null;
}

export function clearCoupon(): void {
  localStorage.removeItem(KEY);
}
