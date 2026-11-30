import { Button, StagePlaceholder, useWorkspaceActive } from "@relay/ui";
import { LoaderCircle, RotateCcw, SlidersHorizontal, TriangleAlert } from "lucide-react";
import { Component, type ReactNode, useCallback, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { VehicleController } from "./control";
import { ControlPanel } from "./ControlPanel";
import { VehicleModelError } from "./manifest";
import type { VehicleScene } from "./scene";
import type { VehicleAsset, VehicleSource } from "./source";
import { VIEW_IDS, VIEW_LABELS } from "./views";

type Phase =
  | { name: "loading" }
  | { name: "missing" }
  | { name: "ready"; asset: VehicleAsset }
  | { name: "error"; code: string };

const ERRORS: Record<string, string> = {
  WEBGL_UNAVAILABLE: "Bu bilgisayarda 3D görünüm (WebGL) açılamadı.",
  MANIFEST_INVALID: "Araç tanım dosyası geçersiz.",
  GLB_INVALID: "Araç modeli okunamadı.",
  GLB_EXTERNAL_RESOURCE: "Araç modeli dış dosyalara bağlı olduğu için açılmadı.",
  GLB_DECODER_REQUIRED: "Araç modeli desteklenmeyen bir sıkıştırma kullanıyor.",
  MODEL_TOO_LARGE: "Araç modeli çok büyük.",
  LOAD_FAILED: "Araç modeli yüklenemedi.",
};

function codeOf(error: unknown): string {
  return error instanceof VehicleModelError ? error.code : "LOAD_FAILED";
}

function Notice({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div data-slot="vehicle-notice" role="status" className="absolute inset-x-0 bottom-3 mx-auto flex w-fit max-w-[92%] items-center gap-3 rounded-lg border border-border bg-popover px-3 py-2 text-sm text-popover-foreground shadow-sm">
      <TriangleAlert className="size-4 shrink-0" aria-hidden="true" />
      <span data-slot="vehicle-notice-text" className="min-w-0">
        <strong>{title}</strong> {children}
      </span>
      {action}
    </div>
  );
}

/**
 * The interactive vehicle for the garage stage. three.js is loaded only when a model exists.
 * Whatever goes wrong stays inside this component: the stage shows the drawing and a sentence,
 * and the voice session, approvals and the rest of the app are untouched.
 */
function Viewer({ source, control }: { source: VehicleSource; control: VehicleController }) {
  const active = useWorkspaceActive();
  const host = useRef<HTMLDivElement>(null);
  const scene = useRef<VehicleScene | null>(null);
  const [phase, setPhase] = useState<Phase>({ name: "loading" });
  const [drawn, setDrawn] = useState(false);
  const [lost, setLost] = useState(false);
  const state = useSyncExternalStore(control.subscribe, control.getState);
  const [panelOpen, setPanelOpen] = useState(false);
  const panelId = useId();
  const [attempt, setAttempt] = useState(0);
  const activeNow = useRef(active);

  useEffect(() => {
    activeNow.current = active;
    scene.current?.setActive(active);
  }, [active]);

  // Fetch once per attempt; a page switch never refetches (the component stays mounted).
  useEffect(() => {
    let alive = true;
    source().then(
      (asset) => {
        if (alive) setPhase(asset ? { name: "ready", asset } : { name: "missing" });
      },
      (error: unknown) => {
        if (alive) setPhase({ name: "error", code: codeOf(error) });
      },
    );
    return () => {
      alive = false;
    };
  }, [source, attempt]);

  const asset = phase.name === "ready" ? phase.asset : null;
  useEffect(() => {
    const element = host.current;
    if (!asset || !element) return;
    // An object, so the checks after each await are not narrowed away.
    const mount = { alive: true };
    const gone = () => !mount.alive;
    let created: VehicleScene | null = null;
    void (async () => {
      const { VehicleScene } = await import("./scene");
      if (gone()) return;
      try {
        created = new VehicleScene(
          element,
          {
            onContextLost: () => {
              setLost(true);
            },
            onContextRestored: () => {
              setLost(false);
            },
          },
          control,
        );
      } catch {
        setPhase({ name: "error", code: "WEBGL_UNAVAILABLE" });
        return;
      }
      scene.current = created;
      created.setActive(activeNow.current);
      try {
        await created.load(asset.glb, asset.manifest);
      } catch (error) {
        if (!gone()) setPhase({ name: "error", code: codeOf(error) });
        return;
      }
      if (!gone()) setDrawn(true);
    })();
    return () => {
      mount.alive = false;
      created?.dispose();
      scene.current = null;
      setDrawn(false);
      setLost(false);
    };
  }, [asset, control]);

  const retry = useCallback(() => {
    setPhase({ name: "loading" });
    setAttempt((current) => current + 1);
  }, []);

  // A lost context leaves the canvas blank (white): hide it and show the drawing meanwhile.
  const showDrawing = phase.name === "missing" || phase.name === "error" || lost;
  const credit = asset?.manifest.credit;

  return (
    <div data-slot="vehicle-viewer" data-phase={phase.name === "ready" && !drawn ? "loading" : phase.name} className="@container relative flex size-full min-h-0 flex-col">
      {/* The panel takes its own room beside (or, when narrow, under) the car; it never covers it. */}
      <div className="flex min-h-0 flex-1 flex-col @[34rem]:flex-row">
      <div data-slot="vehicle-area" className="relative min-h-0 min-w-0 flex-1">
        {showDrawing && <StagePlaceholder note={phase.name === "missing" ? "Bu bilgisayarda araç modeli yok." : "Çizim gösteriliyor."} />}
        <div ref={host} data-slot="vehicle-host" className={showDrawing ? "invisible absolute inset-0" : "absolute inset-0"} />
        {(phase.name === "loading" || (phase.name === "ready" && !drawn)) && (
          <div data-slot="vehicle-loading" role="status" className="pointer-events-none absolute inset-0 grid place-items-center text-sm text-muted-foreground">
            <span data-slot="vehicle-loading-label" className="flex items-center gap-2">
              <LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
              Araç yükleniyor…
            </span>
          </div>
        )}
        {phase.name === "error" && (
          <Notice
            title="3D görünüm kullanılamıyor."
            action={
              <Button size="sm" variant="outline" onClick={retry}>
                <RotateCcw aria-hidden="true" />
                Yeniden dene
              </Button>
            }
          >
            {ERRORS[phase.code] ?? ERRORS.LOAD_FAILED}
          </Notice>
        )}
        {lost && <Notice title="3D görünüm duraklatıldı.">Grafik bağlamı geri gelince devam eder.</Notice>}
      </div>
      {drawn && panelOpen && <ControlPanel id={panelId} control={control} />}
      </div>
      {drawn && (
        <div data-slot="vehicle-toolbar" className="flex shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-border px-3 py-2.5">
          <div className="flex flex-wrap items-center gap-2.5">
          <Button
            size="sm"
            variant={panelOpen ? "default" : "outline"}
            data-slot="vehicle-controls-toggle"
            aria-expanded={panelOpen}
            aria-controls={panelOpen ? panelId : undefined}
            onClick={() => {
              setPanelOpen((open) => !open);
            }}
          >
            <SlidersHorizontal aria-hidden="true" />
            Kontroller
          </Button>
          <div data-slot="vehicle-views" role="group" aria-label="Kamera görünümleri" className="flex flex-wrap gap-0.5 rounded-lg bg-elevated p-0.5">
            {VIEW_IDS.map((id) => (
              <Button
                key={id}
                size="sm"
                variant="ghost"
                className={
                  state.view === id
                    ? "h-7 rounded-md bg-card px-3 shadow-sm hover:bg-card"
                    : "h-7 rounded-md px-3 text-muted-foreground hover:text-foreground"
                }
                aria-pressed={state.view === id}
                onClick={() => {
                  control.execute({ type: "set_view", view: id });
                }}
              >
                {VIEW_LABELS[id]}
              </Button>
            ))}
          </div>
          </div>
          {credit && (
            <p data-slot="vehicle-credit" className="ml-auto min-w-0 truncate text-[0.6875rem] leading-4 text-subtle-foreground" title={credit.source}>
              Model: {credit.author} · {credit.license}
              {credit.rights === "unverified" && " · hakları doğrulanmadı, yalnız yerel"}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export function createVehicleController(): VehicleController {
  return new VehicleController(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
}

class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override render() {
    if (!this.state.failed) return this.props.children;
    return <StagePlaceholder note="3D görünüm kullanılamıyor." />;
  }
}

/**
 * `control` lets the owner keep the vehicle's state above the page (and, later, let the assistant
 * command it); without one the viewer makes its own.
 */
export function VehicleViewer({ source, control }: { source: VehicleSource; control?: VehicleController }) {
  const [own] = useState(() => control ?? createVehicleController());
  return (
    <Boundary>
      <Viewer source={source} control={control ?? own} />
    </Boundary>
  );
}
