/*
 * What Relay knows about a vehicle: semantic parts and lamps, mapped to one model's node and
 * material names. Commands (WP-05D.2/3) will speak "door.front_left", never a node name, so
 * another car only needs another manifest.
 */

/** Parts that open by a percentage: 0 = closed (or unfolded), 100 = fully open. */
export const OPENING_IDS = [
  "door.front_left",
  "door.front_right",
  "door.rear_left",
  "door.rear_right",
  "window.front_left",
  "window.front_right",
  "window.rear_left",
  "window.rear_right",
  "hood",
  "trunk",
  "mirror.left",
  "mirror.right",
  "roof",
] as const;
export type OpeningId = (typeof OPENING_IDS)[number];

/** Every part a manifest may name. Wheels and the steering wheel have no command yet. */
export const PART_IDS = [
  ...OPENING_IDS,
  "steering_wheel",
  "wheel.front_left",
  "wheel.front_right",
  "wheel.rear_left",
  "wheel.rear_right",
] as const;
export type PartId = (typeof PART_IDS)[number];

/** Lamp groups = sets of material names. "headlights" is the low beam. */
export const LAMP_IDS = [
  "headlights",
  "headlights.high",
  "tail",
  "brake",
  "indicator.left",
  "indicator.right",
  "reverse",
  "fog",
  "interior",
] as const;
export type LampId = (typeof LAMP_IDS)[number];

export interface VehiclePart {
  node: string;
  /** hinge: opens by `openAngle` about `axis`. slide: moves along `axis`. spin: turns about it. */
  kind: "hinge" | "slide" | "spin";
  axis: [number, number, number];
  openAngle?: number;
  travel?: number;
}

export interface VehicleManifest {
  schema: 1;
  id: string;
  name: string;
  /** Which way the nose points in the model's frame (Y is up). */
  front: "+z" | "-z" | "+x" | "-x";
  /** Where the driver sits, so "driver door" means the right one. */
  driverSide: "left" | "right";
  parts: Partial<Record<PartId, VehiclePart>>;
  lamps: Partial<Record<LampId, string[]>>;
  /** Features this model cannot show; the UI and later the assistant must say so. */
  unsupported: string[];
  credit: { author: string; source: string; license: string; rights: "verified" | "unverified" } | null;
}

export class VehicleModelError extends Error {
  constructor(readonly code: "MANIFEST_INVALID" | "GLB_INVALID" | "GLB_EXTERNAL_RESOURCE" | "GLB_DECODER_REQUIRED" | "MODEL_TOO_LARGE") {
    super(code);
    this.name = "VehicleModelError";
  }
}

function fail(): never {
  throw new VehicleModelError("MANIFEST_INVALID");
}

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null && !Array.isArray(value);
const text = (value: unknown, max = 200): string => (typeof value === "string" && value.length > 0 && value.length <= max ? value : fail());
const finite = (value: unknown): number => (typeof value === "number" && Number.isFinite(value) ? value : fail());

function part(value: unknown): VehiclePart {
  if (!isRecord(value)) return fail();
  const kind = value.kind;
  if (kind !== "hinge" && kind !== "slide" && kind !== "spin") return fail();
  const axis = value.axis;
  if (!Array.isArray(axis) || axis.length !== 3) return fail();
  const [x, y, z] = axis.map(finite) as [number, number, number];
  if (Math.hypot(x, y, z) < 0.5) return fail();
  return {
    node: text(value.node),
    kind,
    axis: [x, y, z],
    ...(value.openAngle === undefined ? {} : { openAngle: finite(value.openAngle) }),
    ...(value.travel === undefined ? {} : { travel: finite(value.travel) }),
  };
}

/** Strict parse of a manifest from disk or network; unknown part and lamp ids are rejected. */
export function parseManifest(json: string): VehicleManifest {
  let raw: unknown;
  try {
    raw = JSON.parse(json);
  } catch {
    return fail();
  }
  if (!isRecord(raw) || raw.schema !== 1) return fail();
  const front = raw.front;
  if (front !== "+z" && front !== "-z" && front !== "+x" && front !== "-x") return fail();

  const parts: VehicleManifest["parts"] = {};
  if (!isRecord(raw.parts)) return fail();
  for (const [id, value] of Object.entries(raw.parts)) {
    if (!(PART_IDS as readonly string[]).includes(id)) return fail();
    parts[id as PartId] = part(value);
  }
  const lamps: VehicleManifest["lamps"] = {};
  if (!isRecord(raw.lamps)) return fail();
  for (const [id, value] of Object.entries(raw.lamps)) {
    if (!(LAMP_IDS as readonly string[]).includes(id) || !Array.isArray(value)) return fail();
    lamps[id as LampId] = value.map((name) => text(name));
  }
  let credit: VehicleManifest["credit"] = null;
  if (isRecord(raw.credit)) {
    credit = {
      author: text(raw.credit.author),
      source: text(raw.credit.source, 400),
      license: text(raw.credit.license),
      // Anything not explicitly verified is treated as unverified.
      rights: raw.credit.rights === "verified" ? "verified" : "unverified",
    };
  }
  const driverSide = raw.driverSide ?? "left";
  if (driverSide !== "left" && driverSide !== "right") return fail();
  return {
    schema: 1,
    driverSide,
    id: text(raw.id, 80),
    name: text(raw.name, 80),
    front,
    parts,
    lamps,
    unsupported: Array.isArray(raw.unsupported) ? raw.unsupported.map((item) => text(item, 40)) : [],
    credit,
  };
}
