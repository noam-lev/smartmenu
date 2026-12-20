import type { ParsedMenu } from "../../../lib/superadminApi";

export const STEPS = [
  { labelKey: "onb.step.info" },
  { labelKey: "onb.step.menu" },
  { labelKey: "onb.step.images" },
  { labelKey: "onb.step.settings" },
  { labelKey: "onb.step.owner" },
  { labelKey: "onb.step.review" },
] as const;

export type WizardState = {
  name: string;
  slug: string;
  isSlugManual: boolean;
  parsedMenu: ParsedMenu | null;
  bannerUrl: string | null;
  qrLogoUrl: string | null;
  itemImages: Record<string, string>;
  currency: string;
  defaultLocale: string;
  ownerEmail: string;
  planTier: string;
};

export const INITIAL_STATE: WizardState = {
  name: "",
  slug: "",
  isSlugManual: false,
  parsedMenu: null,
  bannerUrl: null,
  qrLogoUrl: null,
  itemImages: {},
  currency: "USD",
  defaultLocale: "he",
  ownerEmail: "",
  planTier: "free",
};

export type StepProps = {
  state: WizardState;
  onChange: (partial: Partial<WizardState>) => void;
};
