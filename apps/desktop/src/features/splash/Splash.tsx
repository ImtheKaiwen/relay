import { BrandTile } from "@relay/ui";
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
        <BrandTile className="size-[4.5rem] rounded-[1.375rem]" markClassName="size-11" />
        <div className="splash-text">
          <div className="splash-word">{tr.appName}</div>
          <div className="splash-tagline">{tr.splashTagline}</div>
        </div>
        <div className="splash-progress" aria-hidden="true">
          <span />
        </div>
      </div>
    </div>
  );
}
