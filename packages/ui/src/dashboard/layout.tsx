import type { ReactNode } from "react";
import { cn } from "../lib/utils";
import { StagePlaceholder, StageReserve } from "./scene";

/*
 * The garage stage and the voice dock, shared by the desktop app and the web demo. No platform call
 * and no product logic: everything arrives as props or slots. Strings are Turkish, the product's
 * language; a second language is not part of this package yet.
 */

/**
 * The showroom. WP-05D mounts the 3D vehicle scene as `scene`; until then a neutral line drawing
 * holds the place and says so. `overlay` carries cards that need attention (cost consent, errors).
 */
export function VehicleStage({
  scene,
  controls,
  overlay,
}: {
  scene?: ReactNode;
  controls?: ReactNode;
  overlay?: ReactNode;
}) {
  return (
    <section data-slot="vehicle-stage" aria-label="Sahne" className="relative flex h-full min-h-40 flex-col overflow-hidden rounded-xl border border-border bg-card">
      <div data-slot="stage-scene" className="relative min-h-0 flex-1 overflow-hidden">
        <div data-slot="stage-canvas" className="absolute inset-0">
          {scene ?? <StagePlaceholder />}
        </div>
        {overlay && (
          <div data-slot="stage-overlay" className="pointer-events-none absolute inset-0 flex flex-col items-center gap-3 overflow-auto p-4 *:pointer-events-auto *:max-w-xl [&>*:not([data-slot=badge])]:w-full">
            {overlay}
          </div>
        )}
      </div>
      {!scene && (
        <div data-slot="stage-reserve-row" className="shrink-0 [@media(max-height:719px)]:hidden">
          <StageReserve />
        </div>
      )}
      {controls && (
        <div data-slot="stage-controls" className="flex shrink-0 flex-wrap justify-center gap-2 border-t border-border p-2">
          {controls}
        </div>
      )}
    </section>
  );
}

/**
 * The voice bar: orb, state, last line, waveform, controls. The waveform sits beside the text when
 * the dock is wide and moves to its own row when it is not; it never disappears.
 */
export function VoiceDock({
  orb,
  status,
  badge,
  detail,
  waveform,
  controls,
  extra,
  emphasis = false,
}: {
  orb: ReactNode;
  status: ReactNode;
  /** Microphone state, next to the status. */
  badge?: ReactNode;
  detail?: ReactNode;
  waveform: ReactNode;
  controls: ReactNode;
  /** A small status at the end of the control row (for example the tone estimate). */
  extra?: ReactNode;
  /** Someone is speaking: the dock's edge gets stronger. */
  emphasis?: boolean;
}) {
  return (
    <section
      data-slot="voice-dock"
      data-emphasis={emphasis}
      aria-label="Sesli asistan"
      className={cn(
        "@container flex shrink-0 flex-col gap-3 rounded-xl border bg-card p-3 transition-colors min-[1200px]:p-4 [@media(max-height:599px)]:gap-2 [@media(max-height:599px)]:p-2",
        emphasis ? "border-input" : "border-border",
      )}
    >
      <div data-slot="dock-main" className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-4 gap-y-2 @min-[34rem]:grid-cols-[auto_minmax(0,16rem)_minmax(0,1fr)] @min-[48rem]:grid-cols-[auto_minmax(0,19rem)_minmax(0,1fr)]">
        {orb}
        <div data-slot="dock-text" className="min-w-0">
          <div data-slot="dock-heading" className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <div data-slot="dock-status" className="text-xl leading-7 font-semibold tracking-tight text-foreground">
              {status}
            </div>
            {badge}
          </div>
          <div data-slot="dock-detail" className="mt-1 line-clamp-2 text-sm text-muted-foreground">
            {detail}
          </div>
        </div>
        <div data-slot="dock-wave" className="col-span-2 min-w-0 @min-[34rem]:col-span-1 [@media(max-height:479px)]:hidden">
          {waveform}
        </div>
      </div>
      <div data-slot="dock-controls" className="flex flex-wrap items-center gap-2">
        {controls}
        {extra && (
          <div data-slot="dock-extra" className="ml-auto min-w-0 text-xs text-muted-foreground">
            {extra}
          </div>
        )}
      </div>
    </section>
  );
}
