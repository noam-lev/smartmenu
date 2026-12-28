import { useEffect, useRef } from "react";

/** Opens the print dialog for the ticket in `ref`, and reports when it is closed. */
export function usePrintTicket(onDone: () => void) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // A receipt is as long as its content. CSS has no "80mm by auto" page, so measure the ticket.
    const page = document.createElement("style");
    const height = Math.ceil(((ref.current?.offsetHeight ?? 0) * 25.4) / 96) + 6;
    page.textContent = `@page { size: 80mm ${Math.max(height, 90)}mm; margin: 0; }`;
    document.head.appendChild(page);
    window.addEventListener("afterprint", onDone, { once: true });
    const timer = window.setTimeout(() => window.print(), 50);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("afterprint", onDone);
      page.remove();
    };
  }, [onDone]);

  return ref;
}
