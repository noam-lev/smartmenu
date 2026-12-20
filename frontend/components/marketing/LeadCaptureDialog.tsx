"use client";

import Modal from "@/components/ui/Modal";
import type { LandingLocale } from "./landingDictionary";
import { landingCopy } from "./landingDictionary";
import type { LeadSource } from "@/lib/marketingApi";
import { LeadCaptureForm } from "./LeadCaptureForm";

type LeadCaptureDialogProps = {
  open: boolean;
  onClose: () => void;
  locale: LandingLocale;
  source?: LeadSource;
};

export function LeadCaptureDialog({ open, onClose, locale, source = "general" }: LeadCaptureDialogProps) {
  const t = landingCopy[locale];
  const title =
    source === "enterprise_plan" ? t.leadEnterpriseTitle : source === "custom_plan" ? t.leadCustomTitle : t.leadModalTitle;
  const sub =
    source === "enterprise_plan" ? t.leadEnterpriseSub : source === "custom_plan" ? t.leadCustomSub : t.leadModalSub;

  return (
    <Modal
      open={open}
      onBackdropPointerDown={onClose}
      ariaLabel={title}
      labelledBy="lead-modal-title"
    >
      <div className="text-start">
        <h2 id="lead-modal-title" className="text-xl font-bold tracking-tight text-espresso">
          {title}
        </h2>
        <p className="mt-2 text-sm leading-snug text-warm-brown">{sub}</p>
      </div>
      <div className="mt-5">
        <LeadCaptureForm key={source} locale={locale} source={source} />
      </div>
      <button
        type="button"
        onClick={onClose}
        className="mt-4 w-full cursor-pointer rounded-sm border border-ticket-rule py-2 text-sm text-warm-brown transition hover:bg-kraft"
      >
        {t.leadClose}
      </button>
    </Modal>
  );
}
