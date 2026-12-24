import { useEffect } from "react";

/** Clears a "saved" message after a few seconds. Errors stay on screen. */
export function useFadingStatus(status: string | null, saved: string, clear: (next: null) => void) {
  useEffect(() => {
    if (status !== saved) return;
    const id = window.setTimeout(() => clear(null), 4000);
    return () => window.clearTimeout(id);
  }, [status, saved, clear]);
}
