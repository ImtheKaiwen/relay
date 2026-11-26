import { type RefObject, useEffect } from "react";

/** A level in 0..1 that the audio pipeline mutates in place; it never causes a React render. */
export interface LevelSource {
  readonly current: number;
}

const REDUCED = "(prefers-reduced-motion: reduce)";

export type Draw = (ctx: CanvasRenderingContext2D, width: number, height: number, timeMs: number) => void;

/**
 * Draw into a canvas with device-pixel-ratio scaling.
 *
 * `fps` 0 draws once. Otherwise frames are drawn at that rate, and ONLY while the canvas is on
 * screen and the document is visible; reduced motion falls back to a single frame. Colours come
 * from CSS, so the visual follows the theme; a theme or size change redraws.
 */
export function useCanvas(ref: RefObject<HTMLCanvasElement | null>, fps: number, draw: Draw): void {
  useEffect(() => {
    const canvas = ref.current;
    // jsdom and very old engines have no 2D context: the text status still carries the state.
    const ctx = canvas?.getContext("2d") ?? null;
    if (!canvas || !ctx) return;
    const motion = window.matchMedia(REDUCED);
    let frame = 0;
    let last = 0;
    let onScreen = true;

    const render = (time: number) => {
      const ratio = window.devicePixelRatio || 1;
      const width = canvas.clientWidth || canvas.width;
      const height = canvas.clientHeight || canvas.height;
      const pixelWidth = Math.round(width * ratio);
      const pixelHeight = Math.round(height * ratio);
      if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
        canvas.width = pixelWidth;
        canvas.height = pixelHeight;
      }
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, width, height);
      const colour = getComputedStyle(canvas).color;
      ctx.fillStyle = colour;
      ctx.strokeStyle = colour;
      draw(ctx, width, height, time);
    };

    const running = () => fps > 0 && onScreen && !document.hidden && !motion.matches;
    const loop = (time: number) => {
      // Capped on any refresh rate (60/120/144 Hz); the slack keeps jitter from skipping a frame.
      if (time - last >= 1000 / fps - 2) {
        last = time;
        render(time);
      }
      if (running()) frame = requestAnimationFrame(loop);
    };
    const restart = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame((time) => {
        render(time);
        last = time;
        if (running()) frame = requestAnimationFrame(loop);
      });
    };

    restart();
    const themed = new MutationObserver(restart);
    themed.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const visible =
      typeof IntersectionObserver === "undefined"
        ? null
        : new IntersectionObserver((entries) => {
            const next = entries.at(-1)?.isIntersecting ?? true;
            if (next !== onScreen) {
              onScreen = next;
              restart();
            }
          });
    visible?.observe(canvas);
    const sized = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(restart);
    sized?.observe(canvas);
    document.addEventListener("visibilitychange", restart);
    motion.addEventListener("change", restart);
    return () => {
      cancelAnimationFrame(frame);
      themed.disconnect();
      visible?.disconnect();
      sized?.disconnect();
      document.removeEventListener("visibilitychange", restart);
      motion.removeEventListener("change", restart);
    };
  }, [ref, fps, draw]);
}
