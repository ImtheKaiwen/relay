import { useCallback, useRef } from "react";
import { cn } from "../lib/utils";
import { type LevelSource, useCanvas } from "./canvas";

const SAMPLE_MS = 50;
const BAR = 3;
const GAP = 3;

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
      const count = Math.max(1, Math.floor((width + GAP) / (BAR + GAP)));
      if (!active) history.current = [];
      else if (time - lastSample.current >= SAMPLE_MS) {
        lastSample.current = time;
        history.current.push(Math.min(1, Math.max(0, level.current)));
        if (history.current.length > count) history.current.splice(0, history.current.length - count);
      }
      const values = history.current;
      for (let i = 0; i < count; i += 1) {
        const value = values[values.length - count + i] ?? 0;
        const barHeight = Math.max(BAR, Math.sqrt(value) * height);
        // Older samples fade towards the left edge.
        ctx.globalAlpha = active ? 0.25 + 0.75 * (i / count) : 0.55;
        const x = i * (BAR + GAP);
        const y = (height - barHeight) / 2;
        ctx.beginPath();
        if (typeof ctx.roundRect === "function") ctx.roundRect(x, y, BAR, barHeight, BAR / 2);
        else ctx.rect(x, y, BAR, barHeight);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    },
    [level, active],
  );

  useCanvas(ref, active ? 20 : 0, draw);

  return (
    <canvas
      ref={ref}
      data-slot="waveform"
      data-active={active}
      aria-hidden="true"
      className={cn("block h-12 w-full", active ? "text-foreground" : "text-input", className)}
    />
  );
}
