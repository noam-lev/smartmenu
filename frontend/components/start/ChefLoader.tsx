"use client";

import { useEffect, useState } from "react";

/** A friendly spinning chef hat with rotating status lines. */
export default function ChefLoader({ messages }: { messages: readonly string[] }) {
  const [i, setI] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setI((n) => (n + 1) % messages.length), 4500);
    return () => clearInterval(timer);
  }, [messages.length]);

  return (
    <div className="flex flex-col items-center gap-4 py-6" role="status" aria-live="polite">
      <style>{`
        @keyframes chef-spin { from { transform: rotateY(0deg); } to { transform: rotateY(360deg); } }
        @keyframes chef-bob { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-6px); } }
        @media (prefers-reduced-motion: reduce) { .chef-spin, .chef-bob { animation: none !important; } }
      `}</style>
      <div className="chef-bob" style={{ animation: "chef-bob 1.8s ease-in-out infinite" }}>
        <svg
          className="chef-spin"
          style={{ animation: "chef-spin 2.4s linear infinite" }}
          width="72"
          height="72"
          viewBox="0 0 64 64"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M20 36c-5.5-1-9-5-9-10 0-5.5 4.5-10 10-10 1.2 0 2.3.2 3.3.6C25.600 12.800 28.600 11 32 11s6.400 1.800 7.700 5.600c1-.4 2.100-.6 3.300-.6 5.500 0 10 4.500 10 10 0 5-3.500 9-9 10v12H20V36Z"
            fill="#FFFDF8"
            stroke="#3E2723"
            strokeWidth="2.5"
            strokeLinejoin="round"
          />
          <path d="M20 44h24" stroke="#3E2723" strokeWidth="2.5" strokeLinecap="round" />
        </svg>
      </div>
      <p className="text-sm font-medium text-warm-brown">{messages[i]}</p>
    </div>
  );
}
