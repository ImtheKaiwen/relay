import { useCallback, useRef } from "react";
import { cn } from "../lib/utils";
import { type LevelSource, useCanvas } from "./canvas";

const SAMPLE_MS = 50;
const BAR = 3;
const GAP = 2;

/**
 * Scrolling level bars, adapted from the data-driven drawing of ElevenLabs UI's waveform (MIT,
 * (c) 2025 Eleven Labs Inc.). Unlike its microphone variants it never asks for the microphone and
 * opens no AudioContext: it only samples the level Relay's own pipeline already publishes.
 */
export function Waveform({
  level,
  active,
  className,
}: {
  level: LevelSource;
  active: boolean;
  className?: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const history = useRef<number[]>([]);
  const lastSample = useRef(0);

  const draw = useCallback(
    (ctx: CanvasRenderingContext2D, width: number, height: number, time: number) => {
      const count = Math.max(1, Math.floor(width / (BAR + GAP)));
      if (!active) history.current = [];
      else if (time - lastSample.current >= SAMPLE_MS) {
        lastSample.current = time;
        history.current.push(Math.min(1, Math.max(0, level.current)));
        if (history.current.length > count) history.current.splice(0, history.current.length - count);
      }
      const values = history.current;
      for (let i = 0; i < count; i += 1) {
        const value = values[values.length - count + i] ?? 0;
        const barHeight = Math.max(2, Math.sqrt(value) * height);
        ctx.globalAlpha = active ? 0.35 + (0.65 * i) / count : 0.3;
        ctx.fillRect(i * (BAR + GAP), (height - barHeight) / 2, BAR, barHeight);
      }
      ctx.globalAlpha = 1;
    },
    [level, active],
  );

  useCanvas(ref, active, draw);

  return (
    <canvas
      ref={ref}
      data-slot="waveform"
      data-active={active}
      aria-hidden="true"
      className={cn("block h-8 w-full", active ? "text-foreground" : "text-subtle-foreground", className)}
    />
  );
}
