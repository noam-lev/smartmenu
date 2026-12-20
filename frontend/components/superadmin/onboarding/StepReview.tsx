"use client";

import { useMemo } from "react";
import { Check, X } from "lucide-react";
import type { StepProps } from "./types";
import { useSuperadminLang } from "../../../context/SuperadminLangContext";

function Badge({ yes }: { yes: boolean }) {
  const { t } = useSuperadminLang();
  return yes ? (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
      <Check className="h-3 w-3" /> {t("common.yes")}
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full bg-zinc-100 px-2 py-0.5 text-xs font-medium text-zinc-500">
      <X className="h-3 w-3" /> {t("common.no")}
    </span>
  );
}

export default function StepReview({ state }: StepProps) {
  const { t } = useSuperadminLang();
  const totalCategories = state.parsedMenu?.categories.length ?? 0;
  const totalItems = useMemo(
    () =>
      state.parsedMenu
        ? state.parsedMenu.categories.reduce(
            (s, c) => s + c.items.length,
            0,
          )
        : 0,
    [state.parsedMenu],
  );
  const totalImages = Object.keys(state.itemImages).length;

  return (
    <div className="space-y-6">
      <h2 className="text-lg font-semibold text-zinc-900">{t("onb.review.title")}</h2>
      <p className="text-sm text-zinc-500">
        {t("onb.review.sub")}
      </p>

      <div className="divide-y divide-zinc-100 rounded-xl border border-zinc-200">
        <Row label={t("onb.review.name")} value={state.name || "—"} />
        <Row label={t("onb.review.slug")} value={state.slug || "—"} />
        <Row label={t("onb.review.currency")} value={state.currency} />
        <Row label={t("onb.review.locale")} value={state.defaultLocale} />
        <Row
          label={t("onb.review.menu")}
          value={t("onb.review.menuValue", { c: totalCategories, i: totalItems })}
        />
        <Row label={t("onb.review.banner")} value={<Badge yes={!!state.bannerUrl} />} />
        <Row label={t("onb.review.qr")} value={<Badge yes={!!state.qrLogoUrl} />} />
        <Row
          label={t("onb.review.photos")}
          value={totalImages > 0 ? t("onb.review.photosValue", { n: totalImages }) : t("onb.review.none")}
        />
        <Row label={t("onb.review.owner")} value={state.ownerEmail || t("onb.review.notAssigned")} />
        <Row label={t("onb.review.plan")} value={t(`plan.${state.planTier}`)} />
      </div>
    </div>
  );
}

function Row({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between px-4 py-3">
      <span className="text-sm font-medium text-zinc-600">{label}</span>
      <span className="text-sm font-semibold text-zinc-900">{value}</span>
    </div>
  );
}
