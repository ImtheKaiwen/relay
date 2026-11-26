import type { VehicleManifest } from "./manifest";

/* Camera viewpoints, derived from the manifest's nose direction: they work for any car. */

export const VIEW_IDS = ["overview", "front", "left", "rear", "right"] as const;
export type ViewId = (typeof VIEW_IDS)[number];

export const VIEW_LABELS: Record<ViewId, string> = {
  overview: "Genel",
  front: "Ön",
  left: "Sol",
  rear: "Arka",
  right: "Sağ",
};

const NOSE: Record<VehicleManifest["front"], number> = { "+z": 0, "+x": Math.PI / 2, "-z": Math.PI, "-x": -Math.PI / 2 };

/** Azimuth (about Y, 0 = +Z) and polar angle (from +Y) of a view. The car's left is nose + 90°. */
export function viewAngles(view: ViewId, front: VehicleManifest["front"]): { azimuth: number; polar: number } {
  const nose = NOSE[front];
  const offset: Record<ViewId, number> = {
    overview: Math.PI / 4,
    front: 0,
    left: Math.PI / 2,
    rear: Math.PI,
    right: -Math.PI / 2,
  };
  return { azimuth: nose + offset[view], polar: view === "overview" ? 1.28 : 1.44 };
}

/**
 * Distance at which a box of this size fits a perspective camera seen from `azimuth`: the width
 * it presents sideways and its height must both fit, whatever the stage's aspect.
 */
export function fitDistance(
  size: { x: number; y: number; z: number },
  azimuth: number,
  verticalFov: number,
  aspect: number,
): number {
  const across = Math.abs(Math.cos(azimuth)) * size.x + Math.abs(Math.sin(azimuth)) * size.z;
  const depth = Math.abs(Math.sin(azimuth)) * size.x + Math.abs(Math.cos(azimuth)) * size.z;
  const halfV = Math.tan(verticalFov / 2);
  const halfH = halfV * Math.max(0.2, aspect);
  const needed = Math.max((across * 1.12) / 2 / halfH, (size.y * 1.7) / 2 / halfV);
  return needed + depth / 2;
}
