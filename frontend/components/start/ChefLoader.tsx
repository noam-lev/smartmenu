"use client";

import { useEffect, useState } from "react";

interface ChefLoaderProps {
  messages: readonly string[];
  /** Menu photos being read; more pages take longer. */
  pages?: number;
  /** When the server started the scan, so a page reload does not restart the bar. */
  startedAt?: string | null;
}

// The server reports no progress, so the bar is an estimate: it moves quickly at first, slows
// down, and never reaches the end. The finished menu replaces it.
const CEILING = 95;
const TICK_MS = 500;

function estimate(elapsedSeconds: number, pages: number): number {
  const pace = 30 * (1 + 0.15 * (Math.max(pages, 1) - 1));
  return Math.round(CEILING * (1 - Math.exp(-elapsedSeconds / pace)));
}

function secondsSince(startedAt: string | null | undefined): number {
  const seconds = startedAt ? (Date.now() - Date.parse(startedAt)) / 1000 : 0;
  // A wrong device clock must not show a nearly full bar, or a frozen one.
  return seconds > 0 && seconds < 600 ? seconds : 0;
}

const HAT_PATH =
  "M20 36c-5.5-1-9-5-9-10 0-5.5 4.5-10 10-10 1.2 0 2.3.2 3.3.6C25.6 12.8 28.6 11 32 11s6.4 1.8 7.7 5.6c1-.4 2.1-.6 3.3-.6 5.5 0 10 4.5 10 10 0 5-3.5 9-9 10v12H20V36Z";

/** The waiting screen of a menu scan: a menu being read, a chef walking the progress bar, status lines. */
export default function ChefLoader({ messages, pages = 1, startedAt }: ChefLoaderProps) {
  const [elapsed, setElapsed] = useState(() => secondsSince(startedAt));
  useEffect(() => {
    const begin = Date.now() - secondsSince(startedAt) * 1000;
    const timer = setInterval(() => setElapsed((Date.now() - begin) / 1000), TICK_MS);
    return () => clearInterval(timer);
  }, [startedAt]);

  const percent = estimate(elapsed, pages);
  const message = messages[Math.floor(elapsed / 4.5) % messages.length];

  return (
    <div className="flex flex-col items-center gap-5 py-6">
      <style>{`
        @keyframes scan-beam { 0%,100% { top: 8%; } 50% { top: 86%; } }
        @keyframes scan-line { 0%,100% { opacity: .35; } 50% { opacity: 1; } }
        @keyframes chef-walk { 0%,100% { transform: translateY(0) rotate(-8deg); } 50% { transform: translateY(-5px) rotate(8deg); } }
        @keyframes bar-stripes { from { background-position: 0 0; } to { background-position: 24px 0; } }
        @media (prefers-reduced-motion: reduce) { .scan-anim { animation: none !important; } }
      `}</style>

      <div
        aria-hidden="true"
        className="relative h-32 w-24 overflow-hidden rounded-xl border-2 border-espresso bg-[#FFFDF8] px-3 py-3"
      >
        {[70, 100, 85, 55, 95, 75, 90].map((width, n) => (
          <div
            key={n}
            className="scan-anim mb-2 h-1.5 rounded-full bg-warm-brown"
            style={{ width: `${width}%`, animation: `scan-line 2.2s ease-in-out ${n * 0.18}s infinite` }}
          />
        ))}
        <div
          className="scan-anim absolute inset-x-0 h-1 bg-terracotta shadow-[0_0_12px_3px_rgba(198,40,40,0.45)]"
          style={{ top: "8%", animation: "scan-beam 2.2s ease-in-out infinite" }}
        />
      </div>

      <div className="w-full max-w-xs">
        <div className="relative h-9">
          <svg
            aria-hidden="true"
            className="scan-anim absolute bottom-0 transition-[inset-inline-start] duration-500 ease-linear"
            style={{ insetInlineStart: `calc(${percent}% - 16px)`, animation: "chef-walk .7s ease-in-out infinite" }}
            width="32"
            height="32"
            viewBox="6 6 52 44"
            fill="none"
          >
            <path d={HAT_PATH} fill="#FFFDF8" stroke="#3E2723" strokeWidth="3" strokeLinejoin="round" />
            <path d="M20 44h24" stroke="#3E2723" strokeWidth="3" strokeLinecap="round" />
          </svg>
        </div>
        <div
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          className="h-3 overflow-hidden rounded-full bg-espresso/10"
        >
          <div
            className="scan-anim h-full rounded-full bg-terracotta transition-[width] duration-500 ease-linear"
            style={{
              width: `${percent}%`,
              backgroundImage:
                "linear-gradient(45deg, rgba(255,255,255,.25) 25%, transparent 25%, transparent 50%, rgba(255,255,255,.25) 50%, rgba(255,255,255,.25) 75%, transparent 75%)",
              backgroundSize: "24px 24px",
              animation: "bar-stripes .9s linear infinite",
            }}
          />
        </div>
        <p className="mt-2 text-center text-xs tabular-nums text-warm-brown">{percent}%</p>
      </div>

      <p role="status" aria-live="polite" className="min-h-10 text-center text-sm font-medium text-warm-brown">
        {message}
      </p>
    </div>
  );
}
