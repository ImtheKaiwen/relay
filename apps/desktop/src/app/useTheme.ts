import { useEffect } from "react";
import type { ThemePreference } from "../shared/state/preferences";

/** Applies light/dark to the token scope; "system" follows the OS live. */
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
