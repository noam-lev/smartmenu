"use client";

import { useRef, useState } from "react";
import { ImagePlus, X } from "lucide-react";
import type { StartText } from "../../lib/startI18n";

/** Optional restaurant banner for the top of the diner menu. */
export default function BannerPicker({
  url,
  onUpload,
  onChange,
  t,
}: {
  url: string | null | undefined;
  onUpload: (file: File) => Promise<string>;
  onChange: (url: string | null) => void;
  t: StartText;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function pick(file: File) {
    setBusy(true);
    setError(null);
    try {
      onChange(await onUpload(file));
    } catch (e) {
      setError(e instanceof Error ? e.message : t.uploadFailed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <p className="text-sm font-medium text-espresso">
        {t.bannerTitle} <span className="font-normal text-[#795548]">({t.optional})</span>
      </p>
      <input
        ref={ref}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) void pick(f);
        }}
      />
      {url ? (
        <div className="relative overflow-hidden rounded-xl border border-ticket-rule">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={url} alt="" className="h-32 w-full object-cover sm:h-44" />
          <button
            type="button"
            onClick={() => onChange(null)}
            aria-label={t.bannerRemove}
            className="absolute end-2 top-2 rounded-full bg-espresso/80 p-1.5 text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : (
        <button
          type="button"
          disabled={busy}
          onClick={() => ref.current?.click()}
          className="flex h-28 w-full flex-col items-center justify-center gap-1 rounded-xl border border-dashed border-[#BCAAA4] text-sm text-[#795548] hover:bg-ticket/60"
        >
          <ImagePlus className="h-5 w-5" />
          {busy ? t.bannerUploading : t.bannerPick}
        </button>
      )}
      {error && <p className="text-sm text-terracotta">{error}</p>}
    </div>
  );
}
