"use client";

import type { ReactNode } from "react";
import { DialogProvider } from "../../../../../context/DialogProvider";
import PastDueBanner from "../../../../../components/admin/billing/PastDueBanner";

export default function TenantAdminLayout({ children }: { children: ReactNode }) {
  return (
    <DialogProvider>
      <PastDueBanner />
      {children}
    </DialogProvider>
  );
}
