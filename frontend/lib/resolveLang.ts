export type WizardLang = "he" | "en";

const isLang = (v: unknown): v is WizardLang => v === "he" || v === "en";

/** The language of the sign-up flow, same order everywhere: ?lang=, saved choice (cookie), browser, English. */
export function resolveWizardLang(
  param: string | null | undefined,
  cookie: string | null | undefined,
  acceptLanguage: string | null | undefined,
): WizardLang {
  if (isLang(param)) return param;
  if (isLang(cookie)) return cookie;
  const first = (acceptLanguage ?? "").split(",")[0]?.trim().toLowerCase() ?? "";
  return first.startsWith("he") || first.startsWith("iw") ? "he" : "en";
}
