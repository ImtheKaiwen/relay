import { type RefObject, useEffect } from "react";

/** A level in 0..1 that the audio pipeline mutates in place; it never causes a React render. */
export interface LevelSource {
  readonly current: number;
}

export function prefersReducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Draw into a canvas with device-pixel-ratio scaling. Animates only while `animate` is true;
 * otherwise draws once. The colour comes from the element's CSS `color`, so the visual follows the
 * theme without knowing it. Redraws when the theme attribute changes.
 */
export function useCanvas(
  ref: RefObject<HTMLCanvasElement | null>,
  animate: boolean,
  draw: (ctx: CanvasRenderingContext2D, width: number, height: number, timeMs: number) => void,
): void {
  useEffect(() => {
    const canvas = ref.current;
    // jsdom and very old engines have no 2D context: the text status still carries the state.
    const ctx = canvas?.getContext("2d") ?? null;
    if (!canvas || !ctx) return;
    let frame = 0;
    const paint = (time: number) => {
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
      if (animate && !prefersReducedMotion()) frame = requestAnimationFrame(paint);
    };
    frame = requestAnimationFrame(paint);
    const themed = new MutationObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(paint);
    });
    themed.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => {
      cancelAnimationFrame(frame);
      themed.disconnect();
    };
  }, [ref, animate, draw]);
}
