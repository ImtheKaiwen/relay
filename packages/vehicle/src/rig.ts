/*
 * Turns the controller's state into the model's pose and lamps. Everything is looked up through
 * the manifest; lamp positions come from the model's own geometry.
 */

import {
  AdditiveBlending,
  Box3,
  CanvasTexture,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  type Object3D,
  PlaneGeometry,
  PointLight,
  Quaternion,
  Sprite,
  SpriteMaterial,
  Vector3,
} from "three";
import type { VehicleController } from "./control";
import { type LampId, OPENING_IDS, type OpeningId, type VehicleManifest, type VehiclePart } from "./manifest";

interface Moving {
  id: OpeningId;
  node: Object3D;
  part: VehiclePart;
  axis: Vector3;
  rest: Quaternion;
  position: Vector3;
}

const GLOW: Record<LampId, { colour: number; intensity: number }> = {
  headlights: { colour: 0xffffff, intensity: 2.6 },
  "headlights.high": { colour: 0xffffff, intensity: 4 },
  // Deeper than the others: a strong red washes out to orange under filmic tone mapping.
  tail: { colour: 0xff0500, intensity: 1.2 },
  brake: { colour: 0xff1a0d, intensity: 3 },
  "indicator.left": { colour: 0xff7a00, intensity: 3 },
  "indicator.right": { colour: 0xff7a00, intensity: 3 },
  reverse: { colour: 0xffffff, intensity: 2 },
  fog: { colour: 0xffffff, intensity: 2 },
  interior: { colour: 0xfff1dc, intensity: 0.9 },
};

/** Direction of the nose on the floor plane, [x, z]. */
const NOSE: Record<VehicleManifest["front"], [number, number]> = { "+z": [0, 1], "-z": [0, -1], "+x": [1, 0], "-x": [-1, 0] };

/** A white disc fading outwards, painted once. `stops`: [radius 0..1, opacity]. */
function radial(stops: [number, number][]): CanvasTexture | null {
  const paint = document.createElement("canvas");
  paint.width = paint.height = 128;
  const context = paint.getContext("2d");
  if (!context) return null;
  const gradient = context.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (const [at, opacity] of stops) gradient.addColorStop(at, `rgb(255 255 255 / ${String(opacity)})`);
  context.fillStyle = gradient;
  context.fillRect(0, 0, 128, 128);
  return new CanvasTexture(paint);
}

export class VehicleRig {
  private readonly moving: Moving[] = [];
  private readonly lamps = new Map<LampId, MeshStandardMaterial[]>();
  /** Halo and spill light of each headlight. */
  private readonly beams: { halo: Sprite; spill: PointLight }[] = [];
  /** Small amber halos: the indicator lenses alone are a few pixels wide. */
  private readonly flashers: { side: LampId; halo: Sprite }[] = [];
  /** Light on the floor ahead of the nose. */
  private pool: Mesh<PlaneGeometry, MeshBasicMaterial> | null = null;
  private readonly textures: CanvasTexture[] = [];
  private readonly turn = new Quaternion();

  /** `model` must already be placed in `scene` (lamp positions are read in world space). */
  constructor(
    private readonly scene: Object3D,
    model: Object3D,
    manifest: VehicleManifest,
    size: Vector3,
  ) {
    for (const id of OPENING_IDS) {
      const part = manifest.parts[id];
      const node = part && model.getObjectByName(part.node);
      if (!part || !node) continue;
      const axis = new Vector3(...part.axis).normalize();
      this.moving.push({ id, node, part, axis, rest: node.quaternion.clone(), position: node.position.clone() });
    }
    const meshes: Mesh[] = [];
    model.traverse((node) => {
      if (node instanceof Mesh) meshes.push(node as Mesh);
    });
    for (const [id, names] of Object.entries(manifest.lamps) as [LampId, string[]][]) {
      const found = new Set<MeshStandardMaterial>();
      for (const mesh of meshes) {
        const material = mesh.material;
        if (material instanceof MeshStandardMaterial && names.includes(material.name)) found.add(material);
      }
      this.lamps.set(id, [...found]);
    }
    this.addBeams(meshes, manifest, size);
    this.addFlashers(meshes, manifest);
  }

  /** Pose and light the model from the controller. `blink` is the indicators' current phase. */
  apply(control: VehicleController, blink: boolean): void {
    for (const { id, node, part, axis, rest, position } of this.moving) {
      const at = control.position(id);
      if (part.kind === "hinge") {
        // The axis is given in the parent's frame, about the node's own origin (the hinge).
        node.quaternion.copy(this.turn.setFromAxisAngle(axis, at * (part.openAngle ?? 0))).multiply(rest);
      } else if (part.kind === "slide") {
        node.position.copy(position).addScaledVector(axis, at * (part.travel ?? 0));
      }
    }
    const low = control.isLit("headlights.low");
    const high = control.isLit("headlights.high");
    const hazard = control.isLit("hazard");
    const on: Partial<Record<LampId, boolean>> = {
      headlights: low || high,
      "headlights.high": high,
      tail: low || high,
      "indicator.left": blink && (hazard || control.isLit("indicator.left")),
      "indicator.right": blink && (hazard || control.isLit("indicator.right")),
      interior: control.isLit("interior"),
    };
    // A material may belong to several groups (one lamp for both beams): lit wins.
    const glow = new Map<MeshStandardMaterial, { colour: number; intensity: number } | null>();
    for (const [id, materials] of this.lamps) {
      for (const material of materials) {
        if (on[id]) glow.set(material, GLOW[id]);
        else if (!glow.has(material)) glow.set(material, null);
      }
    }
    for (const [material, value] of glow) {
      material.emissive.set(value?.colour ?? 0);
      material.emissiveIntensity = value?.intensity ?? 0;
    }
    for (const { side, halo } of this.flashers) halo.visible = on[side] === true;
    const strength = high ? 1 : low ? 0.85 : 0;
    for (const { halo, spill } of this.beams) {
      halo.visible = strength > 0;
      halo.material.opacity = strength;
      // Kept in the scene at zero, so switching never recompiles the shaders.
      spill.intensity = strength * 1.4;
    }
    if (this.pool) {
      this.pool.visible = strength > 0;
      this.pool.material.opacity = strength * 0.55;
    }
  }

  dispose(): void {
    for (const { halo } of this.flashers) {
      halo.removeFromParent();
      halo.material.dispose();
    }
    this.flashers.length = 0;
    for (const { halo, spill } of this.beams) {
      halo.removeFromParent();
      halo.material.dispose();
      spill.removeFromParent();
      spill.dispose();
    }
    this.beams.length = 0;
    if (this.pool) {
      this.pool.removeFromParent();
      this.pool.geometry.dispose();
      this.pool.material.dispose();
      this.pool = null;
    }
    for (const texture of this.textures) texture.dispose();
    this.textures.length = 0;
  }

  /**
   * One halo at the front and one at the back of each indicator mesh (a mesh often holds both
   * ends of one side), placed just outside the lens.
   */
  private addFlashers(meshes: Mesh[], manifest: VehicleManifest): void {
    const [x, z] = NOSE[manifest.front];
    const nose = new Vector3(x, 0, z);
    const side = new Vector3(z, 0, -x);
    const disc = radial([[0, 1], [0.25, 0.7], [1, 0]]);
    if (!disc) return;
    this.textures.push(disc);
    this.scene.updateMatrixWorld(true);
    const point = new Vector3();
    for (const id of ["indicator.left", "indicator.right"] as const) {
      const names = manifest.lamps[id] ?? [];
      for (const mesh of meshes) {
        if (!(mesh.material instanceof MeshStandardMaterial) || !names.includes(mesh.material.name)) continue;
        const ends = [new Box3(), new Box3()] as const;
        const vertices = mesh.geometry.getAttribute("position");
        for (let i = 0; i < vertices.count; i += 1) {
          point.fromBufferAttribute(vertices, i).applyMatrix4(mesh.matrixWorld);
          ends[point.dot(nose) > 0 ? 0 : 1].expandByPoint(point);
        }
        ends.forEach((box, end) => {
          // Too spread out to be one lamp (or nothing at this end): no halo.
          if (box.isEmpty() || box.getSize(new Vector3()).length() > 0.7) return;
          const centre = box.getCenter(new Vector3());
          centre.addScaledVector(nose, end === 0 ? 0.05 : -0.05).addScaledVector(side, Math.sign(centre.dot(side)) * 0.04);
          const halo = new Sprite(new SpriteMaterial({ map: disc, color: GLOW[id].colour, blending: AdditiveBlending, depthWrite: false, transparent: true }));
          halo.scale.set(0.3, 0.22, 1);
          halo.position.copy(centre);
          halo.visible = false;
          this.scene.add(halo);
          mesh.attach(halo);
          this.flashers.push({ side: id, halo });
        });
      }
    }
  }

  private addBeams(meshes: Mesh[], manifest: VehicleManifest, size: Vector3): void {
    const names = manifest.lamps.headlights ?? [];
    const [x, z] = NOSE[manifest.front];
    const nose = new Vector3(x, 0, z);
    const sideways = x !== 0;
    const across = sideways ? size.z : size.x;
    // A hard bright core with a wide faint skirt for the lamp; a plain soft disc for the floor.
    const flare = radial([[0, 1], [0.2, 0.95], [0.4, 0.38], [1, 0]]);
    const disc = radial([[0, 0.85], [1, 0]]);
    if (!flare || !disc) return;
    this.textures.push(flare, disc);
    this.scene.updateMatrixWorld(true);
    let reach = 0;
    for (const mesh of meshes) {
      if (!(mesh.material instanceof MeshStandardMaterial) || !names.includes(mesh.material.name)) continue;
      const box = new Box3().setFromObject(mesh);
      const extent = box.getSize(new Vector3());
      // One material spanning both sides has its middle between the lamps: no halo there.
      if ((sideways ? extent.z : extent.x) > across * 0.4) continue;
      const centre = box.getCenter(new Vector3()).addScaledVector(nose, (sideways ? extent.x : extent.z) / 2 + 0.04);
      const halo = new Sprite(new SpriteMaterial({ map: flare, blending: AdditiveBlending, depthWrite: false, transparent: true }));
      halo.scale.set(0.8, 0.5, 1);
      halo.position.copy(centre);
      halo.visible = false;
      const spill = new PointLight(0xffffff, 0, 1.4, 2);
      spill.position.copy(centre).addScaledVector(nose, 0.18);
      this.scene.add(halo, spill);
      // Follow the part the lamp is mounted on.
      mesh.attach(halo);
      mesh.attach(spill);
      this.beams.push({ halo, spill });
      reach = Math.max(reach, centre.dot(nose));
    }
    if (this.beams.length === 0) return;
    const length = across * 1.7;
    this.pool = new Mesh(new PlaneGeometry(across * 1.5, length), new MeshBasicMaterial({ map: disc, transparent: true, depthWrite: false }));
    this.pool.rotation.set(-Math.PI / 2, 0, Math.atan2(x, z));
    this.pool.position.copy(nose).multiplyScalar(reach + length * 0.42);
    this.pool.position.y = 0.004;
    this.pool.visible = false;
    this.scene.add(this.pool);
  }
}
