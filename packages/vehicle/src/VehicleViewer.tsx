import { Button, StagePlaceholder, useWorkspaceActive } from "@relay/ui";
import { LoaderCircle, RotateCcw, TriangleAlert } from "lucide-react";
import { Component, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { VehicleModelError } from "./manifest";
import type { VehicleScene } from "./scene";
import type { VehicleAsset, VehicleSource } from "./source";
import { VIEW_IDS, VIEW_LABELS, type ViewId } from "./views";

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
function Viewer({ source }: { source: VehicleSource }) {
  const active = useWorkspaceActive();
  const host = useRef<HTMLDivElement>(null);
  const scene = useRef<VehicleScene | null>(null);
  const [phase, setPhase] = useState<Phase>({ name: "loading" });
  const [drawn, setDrawn] = useState(false);
  const [lost, setLost] = useState(false);
  const [view, setView] = useState<ViewId>("overview");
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
        created = new VehicleScene(element, {
          onContextLost: () => {
            setLost(true);
          },
          onContextRestored: () => {
            setLost(false);
          },
        });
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
  }, [asset]);

  const retry = useCallback(() => {
    setPhase({ name: "loading" });
    setAttempt((current) => current + 1);
  }, []);

  // A lost context leaves the canvas blank (white): hide it and show the drawing meanwhile.
  const showDrawing = phase.name === "missing" || phase.name === "error" || lost;
  const credit = asset?.manifest.credit;

  return (
    <div data-slot="vehicle-viewer" data-phase={phase.name === "ready" && !drawn ? "loading" : phase.name} className="relative flex size-full min-h-0 flex-col">
      <div data-slot="vehicle-area" className="relative min-h-0 flex-1">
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
      {drawn && (
        <div data-slot="vehicle-toolbar" className="flex shrink-0 flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 pb-2">
          <div data-slot="vehicle-views" role="group" aria-label="Kamera görünümleri" className="flex gap-1">
            {VIEW_IDS.map((id) => (
              <Button
                key={id}
                size="sm"
                variant={view === id ? "secondary" : "ghost"}
                aria-pressed={view === id}
                onClick={() => {
                  setView(id);
                  scene.current?.setView(id);
                }}
              >
                {VIEW_LABELS[id]}
              </Button>
            ))}
          </div>
          {credit && (
            <p data-slot="vehicle-credit" className="min-w-0 truncate text-xs text-subtle-foreground" title={credit.source}>
              Model: {credit.author} · {credit.license}
              {credit.rights === "unverified" && " · hakları doğrulanmadı, yalnız yerel"}
            </p>
          )}
        </div>
      )}
    </div>
  );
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

export function VehicleViewer({ source }: { source: VehicleSource }) {
  return (
    <Boundary>
      <Viewer source={source} />
    </Boundary>
  );
}
