import { useEffect, useRef } from "react";
import type { LevelRef } from "../../shared/audio/capture";
import { tr } from "../../shared/i18n/tr";
import type { OrbState } from "./sessionReducer";

interface Props {
  state: OrbState;
  micLevel: LevelRef;
  outputLevel: LevelRef;
}

/**
 * Render-only orb. Amplitude is read from mutable refs inside requestAnimationFrame
 * and applied as a CSS transform, so audio never triggers React renders (05 §4).
 * Mic and assistant levels are never mixed: the active one depends on the state.
 */
export function VoiceOrb({ state, micLevel, outputLevel }: Props) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let smoothed = 0;
    let frame = 0;
    const tick = () => {
      const source = state === "speaking" ? outputLevel.current : state === "listening" ? micLevel.current : 0;
      smoothed = smoothed * 0.8 + source * 0.2;
      element.style.transform = reduced ? "none" : `scale(${(1 + smoothed * 0.35).toFixed(3)})`;
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
    };
  }, [state, micLevel, outputLevel]);

  return (
    <div className="orb-wrap">
      <div ref={ref} className="orb" data-state={state} aria-hidden="true" />
      <p role="status" aria-live="polite" style={{ margin: 0 }}>
        {tr.live.orb[state]}
      </p>
    </div>
  );
}
