import { ChevronDown, Settings as SettingsIcon } from "lucide-react";
import type { ReactNode } from "react";
import { BrandMark } from "../components/brand";
import { Button } from "../components/button";
import { StatusIndicator, type StatusTone } from "../components/status-indicator";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/tabs";
import { ThemeToggle } from "../components/theme-toggle";
import { Hint } from "../components/tooltip";
import { cn } from "../lib/utils";
import type { ThemePreference } from "../theme/useTheme";
import { StagePlaceholder, StageReserve } from "./scene";

/*
 * Presentation of the dashboard, shared by the desktop app and the web demo. No platform call and
 * no product logic: everything arrives as props or slots. Strings are Turkish, the product's
 * language; a second language is not part of this package yet.
 */

export function AppHeader({
  model,
  modelId,
  onModel,
  connection,
  theme,
  onTheme,
  onSettings,
  indicator,
  nav,
  notice,
}: {
  /** Name shown to people; `modelId` stays available as the tooltip. */
  model: string | null;
  modelId?: string | null | undefined;
  onModel: () => void;
  connection: { tone: StatusTone; label: string };
  theme: ThemePreference;
  onTheme: (theme: ThemePreference) => void;
  onSettings: () => void;
  /** Shown when audio is live while another screen is open. */
  indicator?: ReactNode;
  nav?: ReactNode;
  /** Confirmations live in the header's free space, so they never cover a control. */
  notice?: ReactNode;
}) {
  return (
    <header data-slot="app-header" className="flex h-16 shrink-0 items-center gap-2 border-b border-border bg-card px-3 min-[900px]:gap-3 min-[900px]:px-5">
      <span data-slot="brand" className="flex shrink-0 items-center gap-2.5 text-foreground">
        <BrandMark />
        <span data-slot="brand-word" className="text-[0.9375rem] font-semibold tracking-[0.24em] max-[759px]:sr-only">
          RELAY
        </span>
      </span>
      {model && (
        <>
          <span data-slot="header-rule" aria-hidden="true" className="h-6 w-px shrink-0 bg-border" />
          <Button variant="ghost" onClick={onModel} title={modelId ?? undefined} className="max-w-64 min-w-0 shrink px-2">
            <span data-slot="model-caption" className="text-xs font-normal text-subtle-foreground max-[1099px]:sr-only">
              Model
            </span>
            <span data-slot="model-name" className="truncate text-sm font-semibold">
              {model}
            </span>
            <ChevronDown aria-hidden="true" className="text-subtle-foreground" />
          </Button>
        </>
      )}
      <div data-slot="header-notice" className="flex min-w-0 flex-1 justify-center">
        {notice}
      </div>
      {indicator}
      <span data-slot="connection" className="shrink-0 rounded-full border border-border px-3 py-1.5 max-[759px]:border-0 max-[759px]:px-1">
        <StatusIndicator tone={connection.tone} label={connection.label} />
      </span>
      {nav}
      <ThemeToggle value={theme} onChange={onTheme} />
      <Hint label="Ayarlar">
        <Button variant="outline" size="icon" aria-label="Ayarlar" onClick={onSettings}>
          <SettingsIcon aria-hidden="true" />
        </Button>
      </Hint>
    </header>
  );
}

/** Showroom stage and voice dock on the left, the side panel on the right. */
export function DashboardLayout({ stage, dock, side }: { stage: ReactNode; dock: ReactNode; side: ReactNode }) {
  return (
    <div
      data-slot="dashboard"
      className="grid min-h-0 flex-1 grid-cols-1 content-start gap-3 overflow-auto p-3 min-[900px]:content-stretch min-[900px]:grid-cols-[minmax(0,1fr)_21rem] min-[900px]:overflow-hidden min-[1200px]:grid-cols-[minmax(0,1fr)_25rem] min-[1200px]:gap-4 min-[1200px]:p-4"
    >
      <div data-slot="dashboard-main" className="flex flex-col gap-3 min-[900px]:min-h-0 min-[900px]:overflow-auto min-[1200px]:gap-4">
        {stage}
        {dock}
      </div>
      <aside data-slot="dashboard-side" aria-label="Görevler ve etkinlik" className="flex flex-col gap-3 min-[900px]:min-h-0 min-[900px]:overflow-auto min-[1200px]:gap-4">
        {side}
      </aside>
    </div>
  );
}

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
    <section data-slot="vehicle-stage" aria-label="Sahne" className="relative flex min-h-60 flex-1 flex-col [@media(max-height:599px)]:min-h-36 overflow-hidden rounded-xl border border-border bg-card max-[899px]:order-2">
      <div data-slot="stage-scene" className="relative min-h-0 flex-1 overflow-hidden">
        <div data-slot="stage-canvas" className="absolute inset-0">
          {scene ?? <StagePlaceholder />}
        </div>
        {overlay && (
          <div data-slot="stage-overlay" className="absolute inset-0 flex flex-col items-center gap-3 overflow-auto p-4 *:max-w-xl [&>*:not([data-slot=badge])]:w-full">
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
  emphasis = false,
}: {
  orb: ReactNode;
  status: ReactNode;
  /** Microphone state, next to the status. */
  badge?: ReactNode;
  detail?: ReactNode;
  waveform: ReactNode;
  controls: ReactNode;
  /** Someone is speaking: the dock's edge gets stronger. */
  emphasis?: boolean;
}) {
  return (
    <section
      data-slot="voice-dock"
      data-emphasis={emphasis}
      aria-label="Sesli asistan"
      className={cn(
        "@container flex shrink-0 flex-col gap-3 rounded-xl border bg-card p-3 transition-colors max-[899px]:order-1 min-[1200px]:p-4 [@media(max-height:599px)]:gap-2 [@media(max-height:599px)]:p-2",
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
        <div data-slot="dock-wave" className="col-span-2 min-w-0 @min-[34rem]:col-span-1">
          {waveform}
        </div>
      </div>
      <div data-slot="dock-controls" className="flex flex-wrap items-center gap-2">
        {controls}
      </div>
    </section>
  );
}

export interface SidePanelTab {
  id: string;
  label: string;
  count?: number;
  content: ReactNode;
}

/** `top` stays visible whatever tab is open (approvals must never be hidden behind a tab). */
export function SidePanel({
  top,
  tabs,
  footer,
  defaultTab,
}: {
  top?: ReactNode;
  tabs: SidePanelTab[];
  footer?: ReactNode;
  defaultTab?: string;
}) {
  return (
    <>
      {top && (
        <div data-slot="side-top" className="flex shrink-0 flex-col gap-3">
          {top}
        </div>
      )}
      <Tabs
        data-slot="side-tabs"
        defaultValue={defaultTab ?? tabs[0]?.id ?? ""}
        className="flex min-h-56 flex-1 flex-col overflow-hidden rounded-xl border border-border bg-card"
      >
        <TabsList aria-label="Panel">
          {tabs.map((tab) => (
            <TabsTrigger key={tab.id} value={tab.id}>
              {tab.label}
              {tab.count ? (
                <span data-slot="tab-count" className="min-w-5 rounded-full bg-elevated px-1.5 text-center text-xs leading-5 font-medium tabular-nums">
                  {tab.count}
                </span>
              ) : null}
            </TabsTrigger>
          ))}
        </TabsList>
        {tabs.map((tab) => (
          <TabsContent key={tab.id} value={tab.id} className="min-h-0 flex-1 overflow-auto p-3">
            {tab.content}
          </TabsContent>
        ))}
      </Tabs>
      {footer && (
        <div data-slot="side-footer" className="shrink-0">
          {footer}
        </div>
      )}
    </>
  );
}
