"use client";

import type { ReactNode } from "react";
import { DialogProvider } from "../../../../../context/DialogProvider";
import OwnerOnly from "../../../../../components/admin/OwnerOnly";
import PastDueBanner from "../../../../../components/admin/billing/PastDueBanner";

export default function TenantAdminLayout({ children }: { children: ReactNode }) {
  return (
    <DialogProvider>
      <OwnerOnly>
        <PastDueBanner />
        {children}
      </OwnerOnly>
    </DialogProvider>
  );
}
