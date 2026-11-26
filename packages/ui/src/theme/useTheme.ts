import { useEffect } from "react";

export type ThemePreference = "light" | "dark" | "system";

/**
 * The single theme switch of the product: `data-theme` on the root element. The shared semantic
 * tokens and the legacy token scope both key off it. Only CSS changes, so switching theme never
 * remounts components or touches a running session. "system" follows the OS live.
 */
export function useTheme(preference: ThemePreference): void {
  useEffect(() => {
    const root = document.documentElement;
    root.classList.add("kaiwen-scope");
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = preference === "dark" || (preference === "system" && media.matches);
      root.dataset.theme = dark ? "dark" : "light";
    };
    apply();
    if (preference !== "system") return;
    media.addEventListener("change", apply);
    return () => {
      media.removeEventListener("change", apply);
    };
  }, [preference]);
}
