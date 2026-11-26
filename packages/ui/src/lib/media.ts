import { useCallback, useSyncExternalStore } from "react";

/** A CSS media query as state. Without `matchMedia` (tests, odd engines) it reads as false. */
export function useMediaQuery(query: string): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const media = typeof window.matchMedia === "function" ? window.matchMedia(query) : null;
      media?.addEventListener("change", onChange);
      return () => {
        media?.removeEventListener("change", onChange);
      };
    },
    [query],
  );
  return useSyncExternalStore(subscribe, () => (typeof window.matchMedia === "function" ? window.matchMedia(query).matches : false));
}
