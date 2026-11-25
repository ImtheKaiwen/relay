import { useEffect, useState } from "react";
import type { LevelRef } from "../../shared/audio/capture";

interface Props {
  level: LevelRef;
  active: boolean;
  label: string;
}

/**
 * Plain functional level bar. It polls the mutable level ref 10 times a second (never per audio frame)
 * and keeps a short peak marker, so a moving bar is visible proof that samples reach the UI.
 */
export function LevelMeter({ level, active, label }: Props) {
  const [shown, setShown] = useState({ value: 0, peak: 0 });

  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => {
      const value = level.current;
      setShown((previous) => ({
        value,
        peak: Math.max(value, previous.peak - 0.04),
      }));
    }, 100);
    return () => {
      window.clearInterval(timer);
    };
  }, [active, level]);

  const value = active ? shown.value : 0;
  const peak = active ? shown.peak : 0;
  const percent = Math.round(value * 100);
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      data-testid="level-meter"
      style={{
        position: "relative",
        height: "14px",
        minWidth: "160px",
        flex: 1,
        border: "1px solid currentColor",
        borderRadius: "7px",
        overflow: "hidden",
        opacity: active ? 1 : 0.5,
      }}
    >
      <div
        data-testid="level-fill"
        style={{
          width: `${String(percent)}%`,
          height: "100%",
          background: "currentColor",
          opacity: 0.55,
          transition: "width 80ms linear",
        }}
      />
      <div
        style={{
          position: "absolute",
          top: 0,
          bottom: 0,
          left: `${String(Math.round(peak * 100))}%`,
          width: "2px",
          background: "currentColor",
        }}
      />
    </div>
  );
}
