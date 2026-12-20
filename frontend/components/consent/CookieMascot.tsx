/** A cookie with a bite out of it, chocolate chips, a smile and a tiny chef's hat. Decorative (aria-hidden). */
export default function CookieMascot({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 120" className={className} aria-hidden="true" focusable="false">
      {/* cookie body with a bite at the top right */}
      <path
        d="M60 22c-22 0-38 16-38 38s16 38 38 38 38-16 38-38c0-5-1-9-3-13-5 1-10-2-12-7-1-5-4-8-9-9-4-4-9-9-14-9z"
        fill="#D9A25F"
        stroke="#3E2723"
        strokeWidth="4"
        strokeLinejoin="round"
      />
      <path d="M34 78c8 10 20 14 32 12" fill="none" stroke="#C48A47" strokeWidth="4" strokeLinecap="round" />
      {/* chips */}
      <g fill="#5D4037">
        <ellipse cx="38" cy="52" rx="4.5" ry="3.5" transform="rotate(-20 38 52)" />
        <ellipse cx="82" cy="72" rx="4.5" ry="3.5" transform="rotate(25 82 72)" />
        <ellipse cx="70" cy="88" rx="4" ry="3" transform="rotate(-10 70 88)" />
        <ellipse cx="30" cy="70" rx="3.5" ry="3" />
      </g>
      {/* face */}
      <circle cx="49" cy="64" r="3.6" fill="#3E2723" />
      <circle cx="71" cy="64" r="3.6" fill="#3E2723" />
      <circle cx="50.2" cy="62.8" r="1.1" fill="#fff" />
      <circle cx="72.2" cy="62.8" r="1.1" fill="#fff" />
      <path d="M52 74c3 5 13 5 16 0" fill="none" stroke="#3E2723" strokeWidth="3.4" strokeLinecap="round" />
      <ellipse cx="42" cy="73" rx="4" ry="2.6" fill="#E9967A" opacity="0.7" />
      <ellipse cx="78" cy="73" rx="4" ry="2.6" fill="#E9967A" opacity="0.7" />
      {/* chef hat */}
      <g stroke="#3E2723" strokeWidth="3.4" strokeLinejoin="round" strokeLinecap="round">
        <path d="M42 36c-7-1-10-9-5-13 3-3 8-3 11-1 2-6 10-8 15-4 3-3 10-2 12 3 5-1 10 3 8 8-1 4-5 6-9 6z" fill="#FFFDF8" />
        <rect x="43" y="34" width="34" height="9" rx="3" fill="#F5F2EB" />
      </g>
      <path d="M50 35v7M60 35v7M70 35v7" stroke="#2E7D32" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
