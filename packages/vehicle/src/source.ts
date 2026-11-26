import { parseManifest, type VehicleManifest } from "./manifest";

export interface VehicleAsset {
  manifest: VehicleManifest;
  glb: ArrayBuffer;
}

/** Where a vehicle comes from. `null` = this installation has none (not an error). */
export type VehicleSource = () => Promise<VehicleAsset | null>;

/**
 * Same-origin files served by the local development or preview server (never part of a build).
 * `base` must be a path on this origin: a model can never be pulled from another host.
 */
export function localHttpSource(base: `/${string}`): VehicleSource {
  if (base.startsWith("//")) throw new Error("vehicle base must be a path on this origin");
  return async () => {
    const manifestResponse = await fetch(`${base}/vehicle.json`, { cache: "no-store" });
    // A static host answers an unknown path with 404 or with its index page.
    if (!manifestResponse.ok || !(manifestResponse.headers.get("content-type") ?? "").includes("json")) return null;
    const manifest = parseManifest(await manifestResponse.text());
    const model = await fetch(`${base}/vehicle.glb`, { cache: "no-store" });
    if (!model.ok) return null;
    return { manifest, glb: await model.arrayBuffer() };
  };
}
