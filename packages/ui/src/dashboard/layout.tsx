import { Settings as SettingsIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "../components/button";
import { StatusIndicator, type StatusTone } from "../components/status-indicator";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/tabs";
import { ThemeToggle } from "../components/theme-toggle";
import { Hint } from "../components/tooltip";
import type { ThemePreference } from "../theme/useTheme";

/*
 * Presentation of the dashboard, shared by the desktop app and the web demo. No platform call and
 * no product logic: everything arrives as props or slots. Strings are Turkish, the product's
 * language; a second language is not part of this package yet.
 */

export function AppHeader({
  model,
  onModel,
  connection,
  theme,
  onTheme,
  onSettings,
  indicator,
  nav,
}: {
  model: string | null;
  onModel: () => void;
  connection: { tone: StatusTone; label: string };
  theme: ThemePreference;
  onTheme: (theme: ThemePreference) => void;
  onSettings: () => void;
  /** Shown when audio is live while another screen is open. */
  indicator?: ReactNode;
  nav?: ReactNode;
}) {
  return (
    <header data-slot="app-header" className="flex h-14 shrink-0 items-center gap-3 border-b border-border bg-card px-4">
      <span data-slot="brand" className="text-base font-semibold tracking-[0.32em] text-foreground">
        RELAY
      </span>
      {model && (
        <Button variant="ghost" size="sm" onClick={onModel} className="max-w-56 font-mono text-xs">
          <span data-slot="model-name" className="truncate">
            {model}
          </span>
        </Button>
      )}
      <div data-slot="header-spacer" className="flex-1" />
      {indicator}
      <StatusIndicator tone={connection.tone} label={connection.label} />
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
      className="grid min-h-0 flex-1 grid-cols-1 content-start gap-3 overflow-auto p-3 min-[900px]:content-stretch min-[900px]:grid-cols-[minmax(0,1fr)_20rem] min-[900px]:overflow-hidden min-[1200px]:grid-cols-[minmax(0,1fr)_23rem]"
    >
      <div data-slot="dashboard-main" className="flex flex-col gap-3 min-[900px]:min-h-0">
        {stage}
        {dock}
      </div>
      <aside data-slot="dashboard-side" aria-label="Görevler ve etkinlik" className="flex flex-col gap-3 min-[900px]:min-h-0">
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
    <section data-slot="vehicle-stage" aria-label="Sahne" className="relative flex min-h-56 flex-1 flex-col max-[899px]:order-2 overflow-hidden rounded-lg border border-border bg-card">
      <div data-slot="stage-scene" className="relative grid min-h-0 flex-1 place-items-center overflow-hidden">
        {scene ?? (
          <div data-slot="stage-placeholder" className="grid w-full max-w-xl justify-items-center gap-3 px-6 text-subtle-foreground">
            <svg viewBox="0 0 400 130" role="img" aria-label="Araç silueti" className="w-full max-w-md">
              <ellipse cx="200" cy="108" rx="190" ry="16" style={{ fill: "var(--stage-floor)" }} />
              <path
                d="M28 92 C30 74 52 66 92 62 C124 38 160 28 204 28 C252 28 292 46 318 62 C352 66 374 74 376 92 L350 96 C346 78 314 78 308 96 L112 96 C106 78 74 78 70 96 Z"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinejoin="round"
              />
              <path d="M128 60 C150 42 176 38 204 38 C238 38 262 48 282 61 Z" fill="none" stroke="currentColor" strokeWidth="1" />
              <circle cx="91" cy="96" r="17" fill="none" stroke="currentColor" strokeWidth="1.5" />
              <circle cx="329" cy="96" r="17" fill="none" stroke="currentColor" strokeWidth="1.5" />
            </svg>
            <p data-slot="stage-note" className="text-xs">
              3D araç sahnesi sonraki aşamada eklenecek.
            </p>
          </div>
        )}
        {overlay && (
          <div data-slot="stage-overlay" className="absolute inset-0 flex flex-col items-center gap-3 overflow-auto p-4 *:max-w-xl [&>*:not([data-slot=badge])]:w-full">
            {overlay}
          </div>
        )}
      </div>
      {controls && (
        <div data-slot="stage-controls" className="flex flex-wrap justify-center gap-2 border-t border-border p-2">
          {controls}
        </div>
      )}
    </section>
  );
}

/** Compact voice bar: orb, status and last line, waveform, controls. */
export function VoiceDock({
  orb,
  status,
  detail,
  waveform,
  controls,
}: {
  orb: ReactNode;
  status: ReactNode;
  detail?: ReactNode;
  waveform: ReactNode;
  controls: ReactNode;
}) {
  return (
    <section data-slot="voice-dock" aria-label="Sesli asistan" className="flex shrink-0 flex-col max-[899px]:order-1 gap-2 rounded-lg border border-border bg-card p-3">
      <div data-slot="dock-main" className="flex items-center gap-3">
        {orb}
        <div data-slot="dock-text" className="min-w-0 flex-1">
          <div data-slot="dock-status" className="text-sm font-semibold text-foreground">
            {status}
          </div>
          <div data-slot="dock-detail" className="text-sm text-muted-foreground">
            {detail}
          </div>
        </div>
        <div data-slot="dock-wave" className="hidden w-48 shrink-0 min-[1100px]:block">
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
        className="flex min-h-48 flex-1 flex-col gap-2 rounded-lg border border-border bg-card p-2"
      >
        <TabsList aria-label="Panel">
          {tabs.map((tab) => (
            <TabsTrigger key={tab.id} value={tab.id}>
              {tab.label}
              {tab.count ? ` (${String(tab.count)})` : ""}
            </TabsTrigger>
          ))}
        </TabsList>
        {tabs.map((tab) => (
          <TabsContent key={tab.id} value={tab.id} className="min-h-0 flex-1 overflow-auto p-2">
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
