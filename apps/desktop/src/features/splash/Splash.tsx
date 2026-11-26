import { BrandMark } from "@relay/ui";
import { useEffect } from "react";
import { tr } from "../../shared/i18n/tr";

export const SPLASH_MS = 700;

/** S0 — brand-only splash; never waits for the runtime (06 §3, PRD-001). */
export function Splash({ onDone }: { onDone: () => void }) {
  useEffect(() => {
    const timer = setTimeout(onDone, SPLASH_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [onDone]);
  return (
    <div className="splash" aria-label={tr.appName}>
      <div className="splash-brand">
        <BrandMark className="size-12" />
        <div className="splash-word">{tr.appName}</div>
      </div>
    </div>
  );
}
