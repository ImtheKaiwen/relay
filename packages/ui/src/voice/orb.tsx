import { useCallback, useRef } from "react";
import { cn } from "../lib/utils";
import { type LevelSource, useCanvas } from "./canvas";
import { ink } from "./ink";

export type OrbVisual = "off" | "idle" | "listening" | "thinking" | "speaking" | "interrupted" | "approval" | "error";

/** Frames per second per state; 0 is a still picture (idle costs nothing). Capped to stay cheap. */
const ORB_FPS: Record<OrbVisual, number> = {
  off: 0,
  error: 0,
  idle: 0,
  approval: 12,
  thinking: 24,
  listening: 30,
  speaking: 30,
  interrupted: 30,
};

const TAU = Math.PI * 2;

/**
 * Monochrome voice orb on a 2D canvas (no WebGL context, no downloaded texture): a lit sphere
 * with drifting inner layers. State names follow ElevenLabs UI's orb (MIT); the drawing is
 * Relay's own. Each state moves differently so it never depends on shade alone:
 * listening = surface follows the voice, thinking = orbiting arcs, speaking = rings travel out.
 * Decorative: the caller states the status in text.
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
  const energy = useRef(0);
  const phase = useRef(0);
  const previous = useRef(0);
  const palette = useRef<Record<"theme" | "light" | "mid" | "deep" | "glow", string> | null>(null);

  const draw = useCallback(
    (ctx: CanvasRenderingContext2D, width: number, height: number, time: number) => {
      const theme = document.documentElement.dataset.theme ?? "";
      if (palette.current?.theme !== theme) {
        const css = getComputedStyle(ctx.canvas);
        const read = (name: string) => css.getPropertyValue(`--orb-${name}`);
        palette.current = { theme, light: read("light"), mid: read("mid"), deep: read("deep"), glow: read("glow") };
      }
      const { light, mid, deep, glow } = palette.current;

      const dt = previous.current ? Math.min(0.1, (time - previous.current) / 1000) : 0;
      previous.current = time;
      const heard = state === "listening" || state === "speaking";
      // Speech levels are small; the square root makes quiet speech visible without clipping loud.
      const target = heard ? Math.sqrt(Math.min(1, Math.max(0, level.current))) : 0;
      // Fast attack, slow release.
      const tau = target > energy.current ? 0.05 : 0.22;
      energy.current += (target - energy.current) * (1 - Math.exp(-dt / tau));
      const e = energy.current;
      const speed = state === "thinking" ? 2.4 : state === "listening" ? 1.1 + e * 2 : state === "speaking" ? 1.6 : 0.5;
      phase.current += dt * speed;
      const p = phase.current;

      const cx = width / 2;
      const cy = height / 2;
      const size = Math.min(width, height);
      const breathe = state === "idle" || state === "approval" ? Math.sin(p * 1.6) * 0.02 : 0;
      const swell = state === "listening" ? e * 0.1 : state === "speaking" ? e * 0.16 : state === "interrupted" ? -0.1 : 0;
      const radius = size * 0.31 * (1 + breathe + swell);
      const wobble = state === "listening" ? 0.018 + e * 0.12 : state === "speaking" ? 0.012 + e * 0.055 : 0.008;

      const contour = (r: number, amount: number, turn: number) => {
        ctx.beginPath();
        for (let i = 0; i <= 96; i += 1) {
          const a = (i / 96) * TAU;
          const bend =
            Math.sin(2 * a + p * 1.3 + turn) * 0.5 +
            Math.sin(3 * a - p * 1.9 + turn * 2) * 0.32 +
            Math.sin(5 * a + p * 2.7) * 0.18;
          const rr = r * (1 + amount * bend);
          const x = cx + Math.cos(a) * rr;
          const y = cy + Math.sin(a) * rr;
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
      };
      const radial = (x: number, y: number, r0: number, r1: number, stops: [number, string][]) => {
        const gradient = ctx.createRadialGradient(x, y, r0, x, y, r1);
        for (const [offset, colour] of stops) gradient.addColorStop(offset, colour);
        return gradient;
      };
      const ring = (r: number, alpha: number, from = 0, to = TAU, line = 1) => {
        ctx.beginPath();
        ctx.arc(cx, cy, r, from, to);
        ctx.lineWidth = line;
        ctx.strokeStyle = ink(mid, alpha);
        ctx.stroke();
      };

      // The element's CSS colour is the semantic red in the error state.
      const errorInk = () => getComputedStyle(ctx.canvas).color;

      if (state === "off" || state === "error") {
        contour(radius, 0, 0);
        ctx.fillStyle = ink(mid, 0.12);
        ctx.fill();
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = state === "error" ? errorInk() : ink(mid, 0.55);
        ctx.stroke();
        ring(radius * 0.62, 0.3);
        if (state === "error") {
          ctx.beginPath();
          ctx.moveTo(cx - radius * 0.7, cy + radius * 0.7);
          ctx.lineTo(cx + radius * 0.7, cy - radius * 0.7);
          ctx.lineWidth = 2;
          ctx.strokeStyle = errorInk();
          ctx.stroke();
        }
        return;
      }

      // Halo.
      const lift = state === "idle" ? 0.07 : 0.12 + e * 0.22;
      ctx.fillStyle = radial(cx, cy, radius * 0.7, size / 2, [
        [0, ink(glow, lift)],
        [1, ink(glow, 0)],
      ]);
      ctx.fillRect(0, 0, width, height);

      // Listening: a translucent shell that follows the incoming voice.
      if (state === "listening") {
        contour(radius * (1.12 + e * 0.08), wobble * 1.3, 2.1);
        ctx.fillStyle = ink(mid, 0.1 + e * 0.08);
        ctx.fill();
        ctx.lineWidth = 1;
        ctx.strokeStyle = ink(mid, 0.22 + e * 0.35);
        ctx.stroke();
      }
      // Speaking: rings travel outward.
      if (state === "speaking") {
        for (let i = 0; i < 3; i += 1) {
          const q = (p * 0.45 + i / 3) % 1;
          ring(radius * (1.02 + q * 0.4), (1 - q) * (0.2 + e * 0.6), 0, TAU, 1.25);
        }
      }

      // Body, lit from the upper left.
      const quiet = state === "idle" ? 0.8 : 1;
      contour(radius, wobble, 0);
      ctx.fillStyle = radial(cx - radius * 0.36, cy - radius * 0.42, radius * 0.05, radius * 1.7, [
        [0, ink(light, quiet)],
        [0.42, ink(mid, quiet)],
        [1, ink(deep, quiet)],
      ]);
      ctx.fill();

      // Inner layers, clipped to the body.
      ctx.save();
      ctx.clip();
      for (let i = 0; i < 3; i += 1) {
        const turn = p * (i === 1 ? -0.7 : 0.9) + (i * TAU) / 3;
        const reach = radius * (state === "thinking" ? 0.62 : 0.4 + e * 0.25);
        const x = cx + Math.cos(turn) * reach;
        const y = cy + Math.sin(turn * 1.15) * reach * 0.8;
        const tone = i === 2 ? deep : light;
        const strength = (i === 2 ? 0.55 : 0.36 + e * 0.2) * quiet;
        ctx.fillStyle = radial(x, y, 0, radius * 0.9, [
          [0, ink(tone, strength)],
          [1, ink(tone, 0)],
        ]);
        ctx.fillRect(cx - radius * 1.4, cy - radius * 1.4, radius * 2.8, radius * 2.8);
      }
      ctx.fillStyle = radial(cx - radius * 0.34, cy - radius * 0.44, 0, radius * 0.55, [
        [0, ink(light, 0.7)],
        [1, ink(light, 0)],
      ]);
      ctx.fillRect(cx - radius, cy - radius, radius * 2, radius * 2);
      ctx.restore();

      // Rim.
      contour(radius, wobble, 0);
      ctx.lineWidth = 1;
      ctx.strokeStyle = ink(light, 0.35);
      ctx.stroke();

      if (state === "idle") ring(radius * 1.24, 0.18);
      if (state === "thinking") {
        const turn = p * 1.5;
        ring(radius * 1.3, 0.14);
        ring(radius * 1.3, 0.95, turn, turn + TAU * 0.18, 2);
        ring(radius * 1.3, 0.6, turn + Math.PI, turn + Math.PI + TAU * 0.1, 2);
      }
      if (state === "interrupted") {
        ctx.setLineDash([10, 8]);
        ring(radius * 1.34, 0.9, 0, TAU, 1.5);
        ctx.setLineDash([]);
      }
      if (state === "approval") {
        ctx.setLineDash([3, 6]);
        ring(radius * 1.34, 0.95, 0, TAU, 2);
        ctx.setLineDash([]);
      }
    },
    [state, level],
  );

  useCanvas(ref, ORB_FPS[state], draw);

  return (
    <canvas
      ref={ref}
      data-slot="orb"
      data-state={state}
      aria-hidden="true"
      className={cn("block size-24 shrink-0 [@media(max-height:599px)]:size-16 [@media(max-height:479px)]:size-12", state === "error" ? "text-destructive" : "text-foreground", className)}
    />
  );
}
