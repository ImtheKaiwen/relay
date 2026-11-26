import { useCallback, useRef } from "react";
import { cn } from "../lib/utils";
import { type LevelSource, useCanvas } from "./canvas";

export type OrbVisual = "off" | "idle" | "listening" | "thinking" | "speaking" | "interrupted" | "approval" | "error";

const ANIMATED: ReadonlySet<OrbVisual> = new Set(["listening", "thinking", "speaking", "interrupted"]);

/**
 * Monochrome voice orb drawn on a 2D canvas (no WebGL context, no downloaded texture). The state
 * names follow ElevenLabs UI's orb (MIT); the drawing is Relay's own. Layers react to the level
 * source; each state also has its own shape so it never depends on shade alone. Decorative: the
 * caller states the status in text.
 */
export function Orb({
  state,
  level,
  className,
}: {
  state: OrbVisual;
  level: LevelSource;
  className?: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const smoothed = useRef(0);

  const draw = useCallback(
    (ctx: CanvasRenderingContext2D, width: number, height: number, time: number) => {
      const target = state === "listening" || state === "speaking" ? Math.min(1, Math.max(0, level.current)) : 0;
      smoothed.current += (target - smoothed.current) * 0.18;
      const energy = smoothed.current;
      const cx = width / 2;
      const cy = height / 2;
      const base = Math.min(width, height) * 0.3;
      const t = time / 1000;
      const dim = state === "off" || state === "error";

      const blob = (radius: number, wobble: number, phase: number, alpha: number, stroke = false) => {
        ctx.globalAlpha = alpha;
        ctx.beginPath();
        for (let i = 0; i <= 64; i += 1) {
          const a = (i / 64) * Math.PI * 2;
          const r = radius * (1 + wobble * (Math.sin(3 * a + phase) * 0.6 + Math.sin(5 * a - phase * 1.3) * 0.4));
          const x = cx + Math.cos(a) * r;
          const y = cy + Math.sin(a) * r;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        if (stroke) ctx.stroke();
        else ctx.fill();
      };

      ctx.lineWidth = 1.5;
      if (state === "speaking") {
        // Outward rings.
        for (let i = 0; i < 3; i += 1) {
          const p = (t * 0.7 + i / 3) % 1;
          blob(base * (1 + p * 0.65), 0, 0, (1 - p) * (0.45 + energy * 0.55), true);
        }
      }
      const swell = state === "listening" ? energy * 0.32 : energy * 0.18;
      const wobble = state === "listening" ? 0.035 + energy * 0.09 : state === "speaking" ? 0.03 : 0.012;
      blob(base * (1.34 + swell), wobble * 1.6, t * 1.1, dim ? 0.06 : 0.16);
      blob(base * (1.14 + swell), wobble * 1.2, -t * 1.6, dim ? 0.12 : 0.34);
      blob(base * (0.92 + swell * 0.6), wobble * 0.7, t * 2.1, dim ? 0.3 : state === "idle" ? 0.55 : 0.92);

      if (state === "thinking") {
        ctx.globalAlpha = 0.9;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(cx, cy, base * 1.45, t * 3, t * 3 + Math.PI * 0.6);
        ctx.stroke();
      }
      if (state === "interrupted" || state === "approval") {
        ctx.globalAlpha = 0.9;
        ctx.setLineDash(state === "approval" ? [4, 5] : [14, 8]);
        blob(base * 1.5, 0, 0, 0.9, true);
        ctx.setLineDash([]);
      }
      if (dim) {
        ctx.globalAlpha = 0.9;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(cx - base, cy + base);
        ctx.lineTo(cx + base, cy - base);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    },
    [state, level],
  );

  useCanvas(ref, ANIMATED.has(state), draw);

  return (
    <canvas
      ref={ref}
      data-slot="orb"
      data-state={state}
      aria-hidden="true"
      className={cn("block size-20", state === "error" ? "text-destructive" : "text-foreground", className)}
    />
  );
}
