"use client";

import { useState } from "react";
import type { StartText } from "../../lib/startI18n";

/** "Delete" with an inline yes/no, for discarding an unfinished draft. */
export default function DeleteDraft({
  t,
  label,
  disabled,
  onDelete,
  className = "",
}: {
  t: StartText;
  label: string;
  disabled?: boolean;
  onDelete: () => Promise<void>;
  className?: string;
}) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!asking) {
    return (
      <button
        type="button"
        disabled={disabled}
        onClick={() => setAsking(true)}
        className={`text-xs text-terracotta underline disabled:opacity-60 ${className}`}
      >
        {label}
      </button>
    );
  }
  return (
    <span role="alertdialog" aria-label={t.deleteDraftAsk} className={`flex flex-wrap items-center gap-x-3 gap-y-1 text-xs ${className}`}>
      <span className="text-warm-brown">{t.deleteDraftAsk}</span>
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          void onDelete().finally(() => {
            setBusy(false);
            setAsking(false);
          });
        }}
        className="font-semibold text-terracotta underline disabled:opacity-60"
      >
        {busy ? t.deleting : t.deleteDraftYes}
      </button>
      <button type="button" disabled={busy} onClick={() => setAsking(false)} className="text-warm-brown underline">
        {t.deleteDraftNo}
      </button>
    </span>
  );
}
