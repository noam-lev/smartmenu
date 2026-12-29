"use client";

import { useEffect, useState } from "react";

interface ChefLoaderProps {
  messages: readonly string[];
  /** Menu photos being read; more pages take longer. */
  pages?: number;
  /** When the server started the scan, so a page reload does not restart the bar. */
  startedAt?: string | null;
  /** Shown once the scan has clearly overrun the estimate. */
  slowMessage?: string;
}

// The server reports no progress, so the bar is an estimate: it moves quickly at first, slows
// down, and never reaches the end. The finished menu replaces it.
const CEILING = 95;
const TICK_MS = 500;
const SLOW_AFTER_SECONDS = 150;
// The bar starts in the logo's orange and turns into the brand green as it fills.
const START_COLOR = "#F5921E";
const END_COLOR = "#2E7D32";

function estimate(elapsedSeconds: number, pages: number): number {
  const pace = 30 * (1 + 0.15 * (Math.max(pages, 1) - 1));
  return Math.round(CEILING * (1 - Math.exp(-elapsedSeconds / pace)));
}

function secondsSince(startedAt: string | null | undefined): number {
  const seconds = startedAt ? (Date.now() - Date.parse(startedAt)) / 1000 : 0;
  // A wrong device clock must not show a nearly full bar, or a frozen one.
  return seconds > 0 && seconds < 600 ? seconds : 0;
}

/** A chef's toque with some volume: shaded puffs, pleats and a band in the brand green. */
function ChefHat() {
  return (
    <svg width="52" height="52" viewBox="0 0 64 64" fill="none" aria-hidden="true">
      <defs>
        <radialGradient id="hat-puff" cx="0.35" cy="0.28" r="0.85">
          <stop offset="0" stopColor="#FFFFFF" />
          <stop offset="0.6" stopColor="#FBF6EC" />
          <stop offset="1" stopColor="#D9CCB8" />
        </radialGradient>
        <linearGradient id="hat-body" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#E6DCCB" />
          <stop offset="0.35" stopColor="#FFFFFF" />
          <stop offset="1" stopColor="#CDBDA5" />
        </linearGradient>
        <linearGradient id="hat-band" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#2E7D32" />
          <stop offset="0.35" stopColor="#4C9A50" />
          <stop offset="1" stopColor="#1F5A23" />
        </linearGradient>
      </defs>
      {/* outline first, so only the outer edge of the overlapping puffs shows */}
      <g stroke="#3E2723" strokeWidth="4">
        <circle cx="18" cy="26" r="13" />
        <circle cx="46" cy="26" r="13" />
        <circle cx="32" cy="18" r="15" />
      </g>
      <circle cx="18" cy="26" r="13" fill="url(#hat-puff)" />
      <circle cx="46" cy="26" r="13" fill="url(#hat-puff)" />
      <circle cx="32" cy="18" r="15" fill="url(#hat-puff)" />
      <path d="M17 33h30l-1.5 21q-13.500 6-27 0Z" fill="url(#hat-body)" />
      <path d="M17 34l1.500 20M47 34l-1.500 20" stroke="#3E2723" strokeWidth="2" strokeLinecap="round" />
      <path d="M25 33l1 13M32 30v16M39 33l-1 13" stroke="#BFAF95" strokeWidth="1.6" strokeLinecap="round" />
      <path
        d="M18.100 46.500q13.900 5 27.800 0l-.5 7.500q-13.400 6-26.800 0Z"
        fill="url(#hat-band)"
        stroke="#3E2723"
        strokeWidth="2"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** The waiting screen of a menu scan: a menu being read, a chef walking the progress bar, status lines. */
export default function ChefLoader({ messages, pages = 1, startedAt, slowMessage }: ChefLoaderProps) {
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
        @keyframes chef-walk {
          0% { transform: perspective(220px) translateY(0) rotateY(-32deg) rotate(-6deg); }
          25% { transform: perspective(220px) translateY(-6px) rotateY(0deg) rotate(0deg); }
          50% { transform: perspective(220px) translateY(0) rotateY(32deg) rotate(6deg); }
          75% { transform: perspective(220px) translateY(-6px) rotateY(0deg) rotate(0deg); }
          100% { transform: perspective(220px) translateY(0) rotateY(-32deg) rotate(-6deg); }
        }
        @keyframes chef-shadow { 0%,50%,100% { transform: scale(1); opacity: 1; } 25%,75% { transform: scale(.7); opacity: .55; } }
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
          className="scan-anim absolute inset-x-0 h-1 bg-fresh-green shadow-[0_0_12px_3px_rgba(46,125,50,0.45)]"
          style={{ top: "8%", animation: "scan-beam 2.2s ease-in-out infinite" }}
        />
      </div>

      <div className="w-full max-w-xs">
        <div className="relative mb-0.5 h-16">
          <div
            className="absolute bottom-0 w-[52px] transition-[inset-inline-start] duration-500 ease-linear"
            style={{ insetInlineStart: `calc(${percent}% - 26px)` }}
          >
            <div className="scan-anim" style={{ animation: "chef-walk 1.4s ease-in-out infinite" }}>
              <ChefHat />
            </div>
            <div
              aria-hidden="true"
              className="scan-anim mx-auto h-1.5 w-8 rounded-[50%] bg-espresso/25 blur-[2px]"
              style={{ animation: "chef-shadow 1.4s ease-in-out infinite" }}
            />
          </div>
        </div>
        <div
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          className="h-3 overflow-hidden rounded-full bg-espresso/10"
        >
          <div
            className="scan-anim h-full rounded-full transition-[width,background-color] duration-500 ease-linear"
            style={{
              width: `${percent}%`,
              backgroundColor: `color-mix(in srgb, ${END_COLOR} ${percent}%, ${START_COLOR})`,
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
      {slowMessage && elapsed > SLOW_AFTER_SECONDS && (
        <p className="text-center text-xs text-warm-brown">{slowMessage}</p>
      )}
    </div>
  );
}
