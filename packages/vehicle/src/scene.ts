import {
  ACESFilmicToneMapping,
  Box3,
  CanvasTexture,
  type Material,
  Mesh,
  MeshBasicMaterial,
  type Object3D,
  PerspectiveCamera,
  PlaneGeometry,
  PMREMGenerator,
  Scene,
  type Texture,
  Vector3,
  WebGLRenderer,
  type WebGLRenderTarget,
  DirectionalLight,
} from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { capabilitiesOf, type VehicleController } from "./control";
import { inspectGlb } from "./glb";
import type { OpeningId, VehicleManifest } from "./manifest";
import { VehicleRig } from "./rig";
import { cspSafeTextures } from "./textures";
import { fitDistance, viewAngles, type ViewId } from "./views";

/*
 * One imperative three.js scene. It draws ON DEMAND only: after a user gesture (including its
 * damping), a camera transition, a moving part, a lamp change or blink, a resize or a theme change
 * - never in a standing loop. While
 * inactive (page hidden) or while the window is hidden or minimised it draws nothing. Everything
 * it creates it disposes.
 *
 * Counters for tests and measurements are written to the canvas' data attributes.
 */

const FOV = 30;
const TRANSITION_MS = 420;
/** Interaction is drawn at no more than this: a 144 Hz screen would otherwise cost twice as much. */
const MAX_FPS = 60;
/** Half a blink of the indicators (about 1.4 Hz; steady with reduced motion). */
const BLINK_MS = 360;

export interface SceneEvents {
  onContextLost: () => void;
  onContextRestored: () => void;
}

export class VehicleScene {
  private readonly renderer: WebGLRenderer;
  private readonly scene = new Scene();
  private readonly camera = new PerspectiveCamera(FOV, 1, 0.1, 200);
  private readonly controls: OrbitControls;
  private environment: WebGLRenderTarget | null = null;
  private model: Object3D | null = null;
  private manifest: VehicleManifest | null = null;
  private rig: VehicleRig | null = null;
  private blinker: ReturnType<typeof setInterval> | null = null;
  private blink = true;
  private viewRequest = 0;
  private unsubscribe: () => void = () => undefined;
  private shadow: Mesh<PlaneGeometry, MeshBasicMaterial> | null = null;
  private readonly size = new Vector3(4.5, 1.2, 2);
  private frame = 0;
  private frames = 0;
  private active = true;
  private disposed = false;
  private lost = false;
  // The host also leaves the state on `window`: a scene created while minimised would otherwise
  // never hear of it and would draw as if visible.
  private minimised = (window as { relayMinimised?: boolean }).relayMinimised === true;
  private lastDraw = 0;
  private drawnSize = { width: 0, height: 0 };
  private transition: { start: number; from: [number, number, number]; to: [number, number, number] } | null = null;
  private readonly observer: ResizeObserver;
  private readonly themed: MutationObserver;
  readonly canvas: HTMLCanvasElement;

  /** Throws when the browser cannot give a WebGL context; the caller shows the fallback. */
  constructor(
    private readonly host: HTMLElement,
    private readonly events: SceneEvents,
    private readonly control: VehicleController,
  ) {
    this.canvas = document.createElement("canvas");
    this.renderer = new WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.toneMapping = ACESFilmicToneMapping;
    this.canvas.dataset.slot = "vehicle-canvas";
    this.canvas.setAttribute("role", "img");
    this.canvas.setAttribute("aria-label", "Aracın üç boyutlu görünümü; sürükleyerek döndürün, tekerlekle yakınlaştırın");
    this.canvas.style.display = "block";
    this.canvas.style.touchAction = "none";
    host.append(this.canvas);

    const key = new DirectionalLight(0xffffff, 1.6);
    key.position.set(4, 7, 5);
    const rim = new DirectionalLight(0xffffff, 1.1);
    rim.position.set(-6, 3, -5);
    this.scene.add(key, rim);
    this.buildEnvironment();

    this.controls = new OrbitControls(this.camera, this.canvas);
    this.controls.enablePan = false;
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.18;
    this.controls.minPolarAngle = 0.35;
    // Never below the floor.
    this.controls.maxPolarAngle = Math.PI / 2 - 0.03;
    this.controls.addEventListener("change", this.invalidate);
    this.controls.addEventListener("start", this.userTurns);
    this.viewRequest = control.getState().viewRequest;
    this.unsubscribe = control.subscribe(this.controlled);

    this.canvas.addEventListener("webglcontextlost", this.contextLost);
    this.canvas.addEventListener("webglcontextrestored", this.contextRestored);
    this.observer = new ResizeObserver(this.resize);
    this.observer.observe(host);
    this.themed = new MutationObserver(this.applyTheme);
    this.themed.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    document.addEventListener("visibilitychange", this.visibility);
    window.addEventListener("relay:window", this.windowState);
    this.applyTheme();
    this.resize();
  }

  async load(glb: ArrayBuffer, manifest: VehicleManifest): Promise<void> {
    inspectGlb(glb);
    const started = performance.now();
    const loader = new GLTFLoader();
    loader.register(cspSafeTextures);
    // The path argument is empty on purpose: a self-contained GLB resolves nothing from it.
    const gltf = await loader.parseAsync(glb, "");
    if (this.disposed) {
      disposeTree(gltf.scene);
      return;
    }
    this.model = gltf.scene;
    this.manifest = manifest;
    const box = new Box3().setFromObject(this.model);
    box.getSize(this.size);
    const centre = box.getCenter(new Vector3());
    // Centre on the turntable, wheels on the floor.
    this.model.position.sub(new Vector3(centre.x, box.min.y, centre.z));
    this.scene.add(this.model);
    this.addContactShadow();
    this.scene.updateMatrixWorld(true);
    this.rig = new VehicleRig(this.scene, this.model, manifest, this.size);
    this.controls.target.set(0, this.size.y * 0.45, 0);
    this.resize();
    this.setView(this.control.getState().view ?? "overview", false);
    this.control.attach(capabilitiesOf(manifest, this.missing()));
    this.reportVisibility();
    this.canvas.dataset.loads = String(Number(this.canvas.dataset.loads ?? 0) + 1);
    this.canvas.dataset.loadMs = String(Math.round(performance.now() - started));
    this.invalidate();
  }

  /** Names of manifest parts and lamp materials the loaded model does not actually contain. */
  missing(): string[] {
    if (!this.model || !this.manifest) return [];
    const model = this.model;
    const materials = new Set<string>();
    model.traverse((node) => {
      if (node instanceof Mesh) for (const material of materialsOf(node as Mesh)) materials.add(material.name);
    });
    const parts = Object.entries(this.manifest.parts)
      .filter(([, part]) => !model.getObjectByName(part.node))
      .map(([id]) => id);
    const lamps = Object.entries(this.manifest.lamps)
      .filter(([, names]) => !names.every((name) => materials.has(name)))
      .map(([id]) => id);
    return [...parts, ...lamps];
  }

  setView(view: ViewId, animate = true): void {
    if (!this.manifest) return;
    const { azimuth, polar } = viewAngles(view, this.manifest.front);
    const distance = fitDistance(this.size, azimuth, (FOV * Math.PI) / 180, this.camera.aspect);
    const to: [number, number, number] = [azimuth, polar, distance];
    this.limits(distance);
    this.canvas.dataset.view = view;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!animate || reduced || !this.active) {
      this.transition = null;
      this.place(...to);
    } else {
      this.transition = { start: performance.now(), from: this.angles(), to };
    }
    this.invalidate();
  }

  setActive(active: boolean): void {
    if (active === this.active) return;
    this.active = active;
    this.canvas.dataset.active = String(active);
    this.reportVisibility();
    if (active) {
      this.resize();
      this.invalidate();
    } else {
      cancelAnimationFrame(this.frame);
      this.frame = 0;
      if (this.transition) {
        this.place(...this.transition.to);
        this.transition = null;
      }
    }
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    cancelAnimationFrame(this.frame);
    this.unsubscribe();
    this.stopBlinking();
    this.control.detach();
    this.rig?.dispose();
    this.observer.disconnect();
    this.themed.disconnect();
    document.removeEventListener("visibilitychange", this.visibility);
    window.removeEventListener("relay:window", this.windowState);
    this.canvas.removeEventListener("webglcontextlost", this.contextLost);
    this.canvas.removeEventListener("webglcontextrestored", this.contextRestored);
    this.controls.dispose();
    if (this.model) disposeTree(this.model);
    if (this.shadow) disposeTree(this.shadow);
    this.environment?.dispose();
    this.renderer.dispose();
    // Give the GPU memory back now instead of at garbage collection.
    this.renderer.forceContextLoss();
    this.canvas.remove();
  }

  private readonly invalidate = () => {
    if (this.frame || !this.active || this.disposed || this.lost || this.minimised || document.hidden) return;
    this.frame = requestAnimationFrame(this.render);
  };

  private readonly render = (time: number) => {
    this.frame = 0;
    if (!this.active || this.disposed || this.lost || this.minimised) return;
    // Wait for the next display frame when this one comes too soon after the last drawing.
    if (time - this.lastDraw < 1000 / MAX_FPS - 2) {
      this.frame = requestAnimationFrame(this.render);
      return;
    }
    this.lastDraw = time;
    let moving = false;
    if (this.transition) {
      const t = Math.min(1, Math.max(0, (time - this.transition.start) / TRANSITION_MS));
      const eased = 1 - (1 - t) ** 3;
      const { from, to } = this.transition;
      // Turn the short way round.
      const turn = Math.atan2(Math.sin(to[0] - from[0]), Math.cos(to[0] - from[0]));
      this.place(from[0] + turn * eased, from[1] + (to[1] - from[1]) * eased, from[2] + (to[2] - from[2]) * eased);
      if (t < 1) moving = true;
      else this.transition = null;
    }
    // True while damping still moves the camera; its "change" event also asks for a frame.
    if (!this.transition && this.controls.update()) moving = true;
    if (this.control.step(time)) moving = true;
    this.rig?.apply(this.control, this.blink);
    const before = performance.now();
    this.renderer.render(this.scene, this.camera);
    this.frames += 1;
    const data = this.canvas.dataset;
    data.frames = String(this.frames);
    data.cpuMs = (performance.now() - before).toFixed(2);
    data.drawCalls = String(this.renderer.info.render.calls);
    data.triangles = String(this.renderer.info.render.triangles);
    data.textures = String(this.renderer.info.memory.textures);
    data.geometries = String(this.renderer.info.memory.geometries);
    data.camera = this.angles()
      .map((value) => value.toFixed(3))
      .join(" ");
    data.pose = this.pose();
    data.lights = this.control.getState().capabilities.lights.filter((id) => this.control.isLit(id)).join(" ");
    if (moving) this.invalidate();
  };

  /** Every opening's drawn position in percent, for tests and measurements. */
  private pose(): string {
    return this.control
      .getState()
      .capabilities.openings.map((id: OpeningId) => `${id}=${(this.control.position(id) * 100).toFixed(1)}`)
      .join(" ");
  }

  private readonly controlled = () => {
    const state = this.control.getState();
    if (state.viewRequest !== this.viewRequest) {
      this.viewRequest = state.viewRequest;
      if (state.view) this.setView(state.view);
    }
    this.syncBlinking();
    this.invalidate();
  };

  /** Whether anyone can see the car; if not, parts take their targets without animating. */
  private seen(): boolean {
    return this.active && !this.minimised && !this.lost && !this.disposed && !document.hidden;
  }

  private reportVisibility(): void {
    // Why nothing is being drawn, if so (for tests and diagnosis).
    this.canvas.dataset.suspended = [!this.active && "page", this.minimised && "minimised", this.lost && "context", document.hidden && "hidden"]
      .filter(Boolean)
      .join(" ");
    this.control.setVisible(this.seen());
    this.syncBlinking();
  }

  /** A timer only while an indicator is on and visible; each tick draws one frame. */
  private syncBlinking(): void {
    const wanted =
      this.seen() &&
      (["indicator.left", "indicator.right", "hazard"] as const).some((id) => this.control.isLit(id)) &&
      !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!wanted) {
      this.stopBlinking();
      return;
    }
    this.blinker ??= setInterval(() => {
      this.blink = !this.blink;
      this.invalidate();
    }, BLINK_MS);
  }

  private stopBlinking(): void {
    if (this.blinker !== null) clearInterval(this.blinker);
    this.blinker = null;
    this.blink = true;
  }

  private angles(): [number, number, number] {
    const offset = this.camera.position.clone().sub(this.controls.target);
    const distance = offset.length() || 1;
    return [Math.atan2(offset.x, offset.z), Math.acos(Math.min(1, Math.max(-1, offset.y / distance))), distance];
  }

  private place(azimuth: number, polar: number, distance: number): void {
    const { target } = this.controls;
    this.camera.position.set(
      target.x + distance * Math.sin(polar) * Math.sin(azimuth),
      target.y + distance * Math.cos(polar),
      target.z + distance * Math.sin(polar) * Math.cos(azimuth),
    );
    this.camera.lookAt(target);
  }

  private limits(fit: number): void {
    this.controls.minDistance = fit * 0.55;
    this.controls.maxDistance = fit * 1.8;
  }

  private readonly userTurns = () => {
    this.transition = null;
    delete this.canvas.dataset.view;
    this.control.cameraMoved();
  };

  private readonly resize = () => {
    const width = this.host.clientWidth;
    const height = this.host.clientHeight;
    // A hidden page measures 0; keep the last size until it is shown again. An unchanged size must
    // leave the camera exactly where the user put it.
    if (width === 0 || height === 0 || (width === this.drawnSize.width && height === this.drawnSize.height)) return;
    this.drawnSize = { width, height };
    const [azimuth, polar, distance] = this.angles();
    const fov = (FOV * Math.PI) / 180;
    const before = fitDistance(this.size, azimuth, fov, this.camera.aspect);
    this.renderer.setSize(width, height, true);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    if (this.model) {
      // Keep the framing the user had: scale the distance by how the fitting distance changed.
      const after = fitDistance(this.size, azimuth, fov, this.camera.aspect);
      this.limits(after);
      this.place(azimuth, polar, distance * (after / before));
    }
    this.invalidate();
  };

  private readonly applyTheme = () => {
    const dark = document.documentElement.dataset.theme === "dark";
    this.renderer.toneMappingExposure = dark ? 1.05 : 1.0;
    this.scene.environmentIntensity = dark ? 0.9 : 1.05;
    if (this.shadow) this.shadow.material.opacity = dark ? 0.85 : 0.5;
    this.invalidate();
  };

  private buildEnvironment(): void {
    this.environment?.dispose();
    const generator = new PMREMGenerator(this.renderer);
    const room = new RoomEnvironment();
    this.environment = generator.fromScene(room, 0.04);
    this.scene.environment = this.environment.texture;
    room.dispose();
    generator.dispose();
  }

  /** A soft neutral ellipse under the car; painted once on a canvas, no shadow pass per frame. */
  private addContactShadow(): void {
    const size = 256;
    const paint = document.createElement("canvas");
    paint.width = paint.height = size;
    const context = paint.getContext("2d");
    if (!context) return;
    const gradient = context.createRadialGradient(size / 2, size / 2, size * 0.1, size / 2, size / 2, size / 2);
    gradient.addColorStop(0, "rgb(0 0 0 / 0.75)");
    gradient.addColorStop(0.6, "rgb(0 0 0 / 0.35)");
    gradient.addColorStop(1, "rgb(0 0 0 / 0)");
    context.fillStyle = gradient;
    context.fillRect(0, 0, size, size);
    const material = new MeshBasicMaterial({ map: new CanvasTexture(paint), transparent: true, depthWrite: false });
    this.shadow = new Mesh(new PlaneGeometry(this.size.x * 1.5, this.size.z * 1.25), material);
    this.shadow.rotation.x = -Math.PI / 2;
    this.shadow.position.y = 0.002;
    this.scene.add(this.shadow);
    this.applyTheme();
  }

  private readonly visibility = () => {
    this.reportVisibility();
    if (document.hidden) this.pause();
    else this.invalidate();
  };

  /** The desktop host reports minimising: WebView2 keeps calling the page "visible" then. */
  private readonly windowState = (event: Event) => {
    this.minimised = (event as CustomEvent<{ minimised?: unknown }>).detail.minimised === true;
    this.reportVisibility();
    if (this.minimised) this.pause();
    else this.invalidate();
  };

  private pause(): void {
    cancelAnimationFrame(this.frame);
    this.frame = 0;
  }

  private readonly contextLost = (event: Event) => {
    event.preventDefault(); // allows the browser to restore it
    this.lost = true;
    cancelAnimationFrame(this.frame);
    this.frame = 0;
    this.reportVisibility();
    this.events.onContextLost();
  };

  private readonly contextRestored = () => {
    this.lost = false;
    // Render-target contents do not survive a lost context.
    this.environment = null;
    this.buildEnvironment();
    this.reportVisibility();
    this.events.onContextRestored();
    this.invalidate();
  };
}

function materialsOf(mesh: Mesh): Material[] {
  return Array.isArray(mesh.material) ? mesh.material : [mesh.material];
}

/** Free the GPU resources of everything under `root` (geometries, materials, textures, bitmaps). */
export function disposeTree(root: Object3D): void {
  const textures = new Set<Texture>();
  root.traverse((node) => {
    if (!(node instanceof Mesh)) return;
    const mesh = node as Mesh;
    mesh.geometry.dispose();
    for (const material of materialsOf(mesh)) {
      for (const value of Object.values(material)) {
        if (value && typeof value === "object" && "isTexture" in value) textures.add(value as Texture);
      }
      material.dispose();
    }
  });
  for (const texture of textures) {
    const image: unknown = texture.image;
    if (typeof ImageBitmap !== "undefined" && image instanceof ImageBitmap) image.close();
    texture.dispose();
  }
}
