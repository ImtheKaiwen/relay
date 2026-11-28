/*
 * The vehicle control contract: what can be asked of a vehicle, what this model can do, and the
 * state of the simulation. No three.js, no React, no model names - the scene reads from here, the
 * control panel writes here, and the assistant (a later work package) will call the same
 * `execute`. It drives a 3D drawing ONLY: nothing here may ever be connected to a real vehicle,
 * CAN bus or OBD port.
 */

import { type LampId, OPENING_IDS, type OpeningId, type VehicleManifest } from "./manifest";
import { VIEW_IDS, type ViewId } from "./views";

export const LIGHT_IDS = ["headlights.low", "headlights.high", "indicator.left", "indicator.right", "hazard", "interior"] as const;
export type LightId = (typeof LIGHT_IDS)[number];

/** Names a person would use, resolved against the model. */
export const OPENING_GROUPS = ["door.driver", "door.passenger", "door.all", "window.all"] as const;
export type OpeningTarget = OpeningId | (typeof OPENING_GROUPS)[number];

export type VehicleCommand =
  | { type: "set_opening"; target: OpeningTarget; percent: number }
  | { type: "set_light"; light: LightId; on: boolean }
  /** -100 full left .. 100 full right. No model supports it yet. */
  | { type: "set_steering"; percent: number }
  | { type: "set_view"; view: ViewId }
  | { type: "reset" };

export type VehicleErrorCode = "invalid_command" | "invalid_value" | "unsupported" | "not_ready";

export type VehicleResult =
  /** Accepted: the target is set; the movement itself may still be running. */
  | { ok: true; changed: boolean; targets: string[] }
  | { ok: false; error: VehicleErrorCode; target?: string };

export interface VehicleCapabilities {
  openings: OpeningId[];
  lights: LightId[];
  steering: boolean;
  driverSide: "left" | "right";
}

export const NO_CAPABILITIES: VehicleCapabilities = { openings: [], lights: [], steering: false, driverSide: "left" };

/** What this manifest AND this loaded model can really do. `missing` = ids the file lacks. */
export function capabilitiesOf(manifest: VehicleManifest, missing: readonly string[] = []): VehicleCapabilities {
  const absent = new Set(missing);
  const openings = OPENING_IDS.filter((id) => {
    const part = manifest.parts[id];
    if (!part || absent.has(id)) return false;
    return (part.kind === "hinge" && !!part.openAngle) || (part.kind === "slide" && !!part.travel);
  });
  const lamp = (id: LampId) => (manifest.lamps[id]?.length ?? 0) > 0 && !absent.has(id);
  const has: Record<LightId, boolean> = {
    "headlights.low": lamp("headlights"),
    "headlights.high": lamp("headlights.high"),
    "indicator.left": lamp("indicator.left"),
    "indicator.right": lamp("indicator.right"),
    hazard: lamp("indicator.left") && lamp("indicator.right"),
    interior: lamp("interior"),
  };
  return { openings, lights: LIGHT_IDS.filter((id) => has[id]), steering: false, driverSide: manifest.driverSide };
}

const isOneOf = <T extends string>(list: readonly T[], value: unknown): value is T =>
  typeof value === "string" && (list as readonly string[]).includes(value);
const inRange = (value: unknown, min: number, max: number): value is number =>
  typeof value === "number" && Number.isFinite(value) && value >= min && value <= max;

export type ParsedCommand = { ok: true; command: VehicleCommand } | { ok: false; error: "invalid_command" | "invalid_value" };

/**
 * Strict check of a command from outside TypeScript (a future tool call). Unknown types, targets,
 * extra keys and out-of-range numbers are refused, never clamped or guessed.
 */
export function parseCommand(input: unknown): ParsedCommand {
  const bad = { ok: false, error: "invalid_command" } as const;
  const badValue = { ok: false, error: "invalid_value" } as const;
  if (typeof input !== "object" || input === null || Array.isArray(input)) return bad;
  const raw = input as Record<string, unknown>;
  const only = (...keys: string[]) => Object.keys(raw).every((key) => key === "type" || keys.includes(key));
  switch (raw.type) {
    case "set_opening":
      if (!only("target", "percent") || !(isOneOf(OPENING_IDS, raw.target) || isOneOf(OPENING_GROUPS, raw.target))) return bad;
      if (!inRange(raw.percent, 0, 100)) return badValue;
      return { ok: true, command: { type: "set_opening", target: raw.target, percent: raw.percent } };
    case "set_light":
      if (!only("light", "on") || !isOneOf(LIGHT_IDS, raw.light)) return bad;
      if (typeof raw.on !== "boolean") return badValue;
      return { ok: true, command: { type: "set_light", light: raw.light, on: raw.on } };
    case "set_steering":
      if (!only("percent")) return bad;
      if (!inRange(raw.percent, -100, 100)) return badValue;
      return { ok: true, command: { type: "set_steering", percent: raw.percent } };
    case "set_view":
      if (!only("view") || !isOneOf(VIEW_IDS, raw.view)) return bad;
      return { ok: true, command: { type: "set_view", view: raw.view } };
    case "reset":
      return only() ? { ok: true, command: { type: "reset" } } : bad;
    default:
      return bad;
  }
}

export interface OpeningState {
  /** Where the part is now, 0..100. */
  current: number;
  /** Where it was asked to be. */
  target: number;
}

export interface VehicleState {
  ready: boolean;
  capabilities: VehicleCapabilities;
  openings: Partial<Record<OpeningId, OpeningState>>;
  lights: Partial<Record<LightId, boolean>>;
  /** null: the user has turned the camera by hand. */
  view: ViewId | null;
  /** Grows with every camera request, so asking for the same view again frames it again. */
  viewRequest: number;
}

interface Motion extends OpeningState {
  velocity: number;
}

/** Stiffness of the critically damped spring (1/s): a full opening settles in about a second. */
const OMEGA = 8;
/** Largest step integrated at once, so a hiccup does not make a part jump. */
const MAX_STEP_MS = 64;
/** While moving, listeners hear about progress at most this often. */
const PROGRESS_MS = 100;

/**
 * Holds the simulated vehicle. Movement is a critically damped spring per part: continuous in
 * position and speed, so a command in the opposite direction turns a moving part round without a
 * jump, and any number of parts move together. Nothing runs by itself: whoever draws calls
 * `step`. While nothing can be seen (`setVisible(false)`) or the user prefers reduced motion,
 * parts take their targets at once.
 */
export class VehicleController {
  private capabilities = NO_CAPABILITIES;
  private ready = false;
  private visible = true;
  private readonly motions = new Map<OpeningId, Motion>();
  private readonly lit = new Set<LightId>();
  private view: ViewId | null = "overview";
  private viewRequest = 0;
  private lastStep: number | null = null;
  private lastProgress = 0;
  private readonly listeners = new Set<() => void>();
  private snapshot: VehicleState | null = null;

  constructor(private readonly reducedMotion: () => boolean = () => false) {}

  /** A model is on screen. Values set before (retry, reload) are kept where still supported. */
  attach(capabilities: VehicleCapabilities): void {
    this.capabilities = capabilities;
    for (const id of [...this.motions.keys()]) if (!capabilities.openings.includes(id)) this.motions.delete(id);
    for (const id of capabilities.openings) if (!this.motions.has(id)) this.motions.set(id, { current: 0, target: 0, velocity: 0 });
    for (const id of [...this.lit]) if (!capabilities.lights.includes(id)) this.lit.delete(id);
    this.ready = true;
    this.notify();
  }

  /** The model went away; commands answer `not_ready` until it is back. */
  detach(): void {
    if (!this.ready) return;
    this.settle();
    this.ready = false;
    this.notify();
  }

  readonly subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  /** Stable between notifications (React's `useSyncExternalStore`). */
  readonly getState = (): VehicleState => {
    this.snapshot ??= {
      ready: this.ready,
      capabilities: this.capabilities,
      openings: Object.fromEntries([...this.motions].map(([id, { current, target }]) => [id, { current, target }])),
      lights: Object.fromEntries(this.capabilities.lights.map((id) => [id, this.lit.has(id)])),
      view: this.view,
      viewRequest: this.viewRequest,
    };
    return this.snapshot;
  };

  /** 0..1 position of a part now, for drawing. */
  position(id: OpeningId): number {
    return (this.motions.get(id)?.current ?? 0) / 100;
  }

  isLit(id: LightId): boolean {
    return this.lit.has(id);
  }

  isMoving(): boolean {
    for (const motion of this.motions.values()) if (motion.current !== motion.target) return true;
    return false;
  }

  execute(command: VehicleCommand): VehicleResult {
    const parsed = parseCommand(command);
    if (!parsed.ok) return parsed;
    if (!this.ready) return { ok: false, error: "not_ready" };
    const checked = parsed.command;
    switch (checked.type) {
      case "set_opening":
        return this.open(checked.target, checked.percent);
      case "set_light":
        return this.light(checked.light, checked.on);
      case "set_steering":
        return { ok: false, error: "unsupported", target: "steering_wheel" };
      case "set_view": {
        const changed = this.view !== checked.view;
        this.view = checked.view;
        this.viewRequest += 1;
        this.notify();
        return { ok: true, changed, targets: [checked.view] };
      }
      case "reset":
        return this.reset();
    }
  }

  /** The user turned the camera: no named view is selected any more. */
  cameraMoved(): void {
    if (this.view === null) return;
    this.view = null;
    this.notify();
  }

  /** Whether the car is on screen; if not, commands take effect without animating. */
  isVisible(): boolean {
    return this.visible;
  }

  setVisible(visible: boolean): void {
    this.visible = visible;
    if (!visible && this.isMoving()) {
      this.settle();
      this.notify();
    }
  }

  /** Advance all moving parts to `now` (ms). Returns whether anything is still moving. */
  step(now: number): boolean {
    if (!this.isMoving()) {
      this.lastStep = null;
      return false;
    }
    const elapsed = this.lastStep === null ? 0 : Math.min(MAX_STEP_MS, Math.max(0, now - this.lastStep));
    this.lastStep = now;
    const dt = elapsed / 1000;
    const decay = Math.exp(-OMEGA * dt);
    let arrived = false;
    for (const motion of this.motions.values()) {
      if (motion.current === motion.target) continue;
      const offset = motion.current - motion.target;
      const drive = motion.velocity + OMEGA * offset;
      motion.current = motion.target + (offset + drive * dt) * decay;
      motion.velocity = (motion.velocity - OMEGA * drive * dt) * decay;
      // The ends are hard stops: a door never swings into the body.
      if (motion.current < 0 || motion.current > 100) {
        motion.current = Math.min(100, Math.max(0, motion.current));
        motion.velocity = 0;
      }
      if (Math.abs(motion.current - motion.target) < 0.2 && Math.abs(motion.velocity) < 4) {
        motion.current = motion.target;
        motion.velocity = 0;
        arrived = true;
      }
    }
    const moving = this.isMoving();
    if (!moving) this.lastStep = null;
    if (arrived || now - this.lastProgress >= PROGRESS_MS) {
      this.lastProgress = now;
      this.notify();
    }
    return moving;
  }

  private resolve(target: OpeningTarget): OpeningId[] {
    const side = this.capabilities.driverSide;
    const other = side === "left" ? "right" : "left";
    let named: OpeningId[];
    if (target === "door.driver") named = [`door.front_${side}`];
    else if (target === "door.passenger") named = [`door.front_${other}`];
    else if (target === "door.all") named = OPENING_IDS.filter((id) => id.startsWith("door."));
    else if (target === "window.all") named = OPENING_IDS.filter((id) => id.startsWith("window."));
    else named = [target];
    return named.filter((id) => this.capabilities.openings.includes(id));
  }

  private open(target: OpeningTarget, percent: number): VehicleResult {
    const ids = this.resolve(target);
    if (ids.length === 0) return { ok: false, error: "unsupported", target };
    let changed = false;
    for (const id of ids) {
      const motion = this.motions.get(id);
      if (!motion || motion.target === percent) continue;
      motion.target = percent;
      changed = true;
    }
    if (changed) {
      if (!this.visible || this.reducedMotion()) this.settle();
      this.notify();
    }
    return { ok: true, changed, targets: ids };
  }

  private light(id: LightId, on: boolean): VehicleResult {
    if (!this.capabilities.lights.includes(id)) return { ok: false, error: "unsupported", target: id };
    const changed = this.lit.has(id) !== on;
    if (changed) {
      if (on) {
        this.lit.add(id);
        // One direction at a time, as on a real column stalk.
        if (id === "indicator.left") this.lit.delete("indicator.right");
        if (id === "indicator.right") this.lit.delete("indicator.left");
      } else this.lit.delete(id);
      this.notify();
    }
    return { ok: true, changed, targets: [id] };
  }

  /** Everything closed and off, camera back to the overview. */
  private reset(): VehicleResult {
    let changed = this.view !== "overview" || this.lit.size > 0;
    for (const motion of this.motions.values()) {
      if (motion.target !== 0) changed = true;
      motion.target = 0;
    }
    this.lit.clear();
    this.view = "overview";
    this.viewRequest += 1;
    if (!this.visible || this.reducedMotion()) this.settle();
    this.notify();
    return { ok: true, changed, targets: [...this.motions.keys(), ...this.capabilities.lights, "overview"] };
  }

  private settle(): void {
    for (const motion of this.motions.values()) {
      motion.current = motion.target;
      motion.velocity = 0;
    }
    this.lastStep = null;
  }

  private notify(): void {
    this.snapshot = null;
    for (const listener of this.listeners) listener();
  }
}
