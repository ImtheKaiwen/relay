import { VehicleModelError } from "./manifest";

/*
 * Checks a GLB before it reaches the loader. The release CSP forbids blob:/data: fetches, blob:
 * workers and WebAssembly (measured: scripts/windows/csp_vehicle_probe.py), and a model must never
 * make the app reach the network: only self-contained, uncompressed GLB files are accepted.
 */

export const MAX_MODEL_BYTES = 64 * 1024 * 1024;

const BLOCKED_EXTENSIONS = ["KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_meshopt_compression", "KHR_texture_basisu"];

interface GltfJson {
  buffers?: { uri?: string }[];
  images?: { uri?: string; bufferView?: number; mimeType?: string }[];
  extensionsUsed?: string[];
}

export function inspectGlb(data: ArrayBuffer): { images: number } {
  if (data.byteLength > MAX_MODEL_BYTES) throw new VehicleModelError("MODEL_TOO_LARGE");
  if (data.byteLength < 20) throw new VehicleModelError("GLB_INVALID");
  const view = new DataView(data);
  // "glTF", version 2, then a JSON chunk.
  if (view.getUint32(0, true) !== 0x46546c67 || view.getUint32(4, true) !== 2) throw new VehicleModelError("GLB_INVALID");
  const length = view.getUint32(12, true);
  if (view.getUint32(16, true) !== 0x4e4f534a || 20 + length > data.byteLength) throw new VehicleModelError("GLB_INVALID");
  let json: GltfJson;
  try {
    json = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 20, length))) as GltfJson;
  } catch {
    throw new VehicleModelError("GLB_INVALID");
  }
  const external = [...(json.buffers ?? []), ...(json.images ?? [])].some((item) => item.uri !== undefined);
  if (external) throw new VehicleModelError("GLB_EXTERNAL_RESOURCE");
  if ((json.extensionsUsed ?? []).some((name) => BLOCKED_EXTENSIONS.includes(name))) {
    throw new VehicleModelError("GLB_DECODER_REQUIRED");
  }
  return { images: json.images?.length ?? 0 };
}
