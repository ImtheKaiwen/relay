import { useEffect } from "react";
import { tr } from "../../shared/i18n/tr";

export const SPLASH_MS = 700;

/** S0 — text-only splash; never waits for the runtime (06 §3, PRD-001). */
export function Splash({ onDone }: { onDone: () => void }) {
  useEffect(() => {
    const timer = setTimeout(onDone, SPLASH_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [onDone]);
  return (
    <div className="splash" aria-label={tr.appName}>
      <div className="splash-word">{tr.appName}</div>
    </div>
  );
}
