import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BoxGeometry, Group, Mesh, MeshStandardMaterial, Texture } from "three";
import { inspectGlb, MAX_MODEL_BYTES } from "./glb";
import { parseManifest, VehicleModelError } from "./manifest";
import { disposeTree } from "./scene";
import { localHttpSource, type VehicleSource } from "./source";
import { VehicleViewer } from "./VehicleViewer";
import { fitDistance, VIEW_IDS, viewAngles } from "./views";

const manifest = {
  schema: 1,
  id: "test-car",
  name: "Test aracı",
  front: "+z",
  parts: { "door.front_left": { node: "left_door", kind: "hinge", axis: [0, -1, 0], openAngle: 1 } },
  lamps: { headlights: ["lamp_a"] },
  unsupported: ["window"],
  credit: { author: "a", source: "https://example.invalid/m", license: "CC BY 4.0" },
};

/** A minimal GLB container around a JSON chunk (our own bytes, no third-party model). */
function glb(json: unknown): ArrayBuffer {
  const text = new TextEncoder().encode(JSON.stringify(json));
  const padded = Math.ceil(text.length / 4) * 4;
  const buffer = new ArrayBuffer(20 + padded);
  const view = new DataView(buffer);
  view.setUint32(0, 0x46546c67, true);
  view.setUint32(4, 2, true);
  view.setUint32(8, buffer.byteLength, true);
  view.setUint32(12, padded, true);
  view.setUint32(16, 0x4e4f534a, true);
  new Uint8Array(buffer, 20).fill(0x20);
  new Uint8Array(buffer, 20).set(text);
  return buffer;
}

const code = (run: () => unknown): string => {
  try {
    run();
  } catch (error) {
    return error instanceof VehicleModelError ? error.code : "other";
  }
  return "accepted";
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("vehicle manifest", () => {
  it("maps semantic parts to node names and treats unproven rights as unverified", () => {
    const parsed = parseManifest(JSON.stringify(manifest));
    expect(parsed.parts["door.front_left"]?.node).toBe("left_door");
    expect(parsed.credit?.rights).toBe("unverified");
    expect(parsed.unsupported).toEqual(["window"]);
  });

  it("rejects unknown part ids, bad axes and non-JSON", () => {
    expect(code(() => parseManifest("{"))).toBe("MANIFEST_INVALID");
    expect(code(() => parseManifest(JSON.stringify({ ...manifest, parts: { door_lf_ok: manifest.parts["door.front_left"] } })))).toBe("MANIFEST_INVALID");
    expect(code(() => parseManifest(JSON.stringify({ ...manifest, parts: { hood: { node: "h", kind: "hinge", axis: [0, 0, 0] } } })))).toBe("MANIFEST_INVALID");
    expect(code(() => parseManifest(JSON.stringify({ ...manifest, schema: 2 })))).toBe("MANIFEST_INVALID");
  });
});

describe("model file checks", () => {
  it("accepts a self-contained GLB and counts embedded images", () => {
    expect(inspectGlb(glb({ asset: { version: "2.0" }, images: [{ bufferView: 0 }] }))).toEqual({ images: 1 });
  });

  it("refuses anything that would reach outside the file or need a decoder the CSP blocks", () => {
    expect(code(() => inspectGlb(glb({ buffers: [{ uri: "https://example.invalid/a.bin" }] })))).toBe("GLB_EXTERNAL_RESOURCE");
    expect(code(() => inspectGlb(glb({ images: [{ uri: "paint.png" }] })))).toBe("GLB_EXTERNAL_RESOURCE");
    expect(code(() => inspectGlb(glb({ extensionsUsed: ["KHR_draco_mesh_compression"] })))).toBe("GLB_DECODER_REQUIRED");
    expect(code(() => inspectGlb(new ArrayBuffer(8)))).toBe("GLB_INVALID");
    expect(code(() => inspectGlb({ byteLength: MAX_MODEL_BYTES + 1 } as ArrayBuffer))).toBe("MODEL_TOO_LARGE");
  });
});

describe("camera views", () => {
  it("are derived from the nose direction, so they hold for any car", () => {
    expect(viewAngles("front", "+z").azimuth).toBe(0);
    expect(viewAngles("front", "-z").azimuth).toBe(Math.PI);
    expect(viewAngles("rear", "+z").azimuth).toBe(Math.PI);
    expect(viewAngles("left", "+z").azimuth).toBe(Math.PI / 2);
    expect(VIEW_IDS).toHaveLength(5);
  });

  it("step back on a narrow stage so the car still fits", () => {
    const size = { x: 2, y: 1.2, z: 4.6 };
    expect(fitDistance(size, Math.PI / 2, 0.52, 0.9)).toBeGreaterThan(fitDistance(size, Math.PI / 2, 0.52, 2.2));
  });
});

describe("local source", () => {
  it("asks only for paths on this origin and reports a missing model as none", async () => {
    const fetched: string[] = [];
    vi.stubGlobal("fetch", (url: string) => {
      fetched.push(url);
      return Promise.resolve({ ok: false, headers: new Headers() });
    });
    expect(await localHttpSource("/__vehicle")()).toBeNull();
    expect(fetched).toEqual(["/__vehicle/vehicle.json"]);
    expect(() => localHttpSource("//elsewhere.invalid")).toThrow();
  });
});

describe("resource cleanup", () => {
  it("disposes every geometry, material and texture of the model", () => {
    const geometry = new BoxGeometry();
    const texture = new Texture();
    const materials = [new MeshStandardMaterial({ map: texture }), new MeshStandardMaterial()];
    const root = new Group();
    root.add(new Mesh(geometry, materials), new Mesh(geometry, materials[1]));
    const disposed = new Set<object>();
    for (const item of [geometry, texture, ...materials]) {
      item.addEventListener("dispose", () => {
        disposed.add(item);
      });
    }
    disposeTree(root);
    expect(disposed.size).toBe(4);
  });
});

describe("viewer states", () => {
  const show = (source: VehicleSource) => render(<VehicleViewer source={source} />);

  it("says so when there is no local model and keeps the drawing", async () => {
    show(() => Promise.resolve(null));
    await waitFor(() => {
      expect(screen.getByText("Bu bilgisayarda araç modeli yok.")).toBeInTheDocument();
    });
    expect(screen.queryByRole("group", { name: "Kamera görünümleri" })).toBeNull();
  });

  it("contains a load error and retries on request, without reloading by itself", async () => {
    const source = vi.fn<VehicleSource>().mockRejectedValueOnce(new VehicleModelError("GLB_INVALID")).mockResolvedValue(null);
    const view = show(source);
    await waitFor(() => {
      expect(screen.getByText(/Araç modeli okunamadı/)).toBeInTheDocument();
    });
    view.rerender(<VehicleViewer source={source} />);
    expect(source).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: "Yeniden dene" }));
    await waitFor(() => {
      expect(source).toHaveBeenCalledTimes(2);
    });
  });

  it("ships no model data", () => {
    const manifestSource = readFileSync("src/manifest.ts", "utf-8");
    expect(manifestSource).not.toMatch(/door_front_left|wheel_front_left|vehicle_root/);
  });
});
