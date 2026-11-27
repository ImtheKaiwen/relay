import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { act } from "react";
import { Group, Mesh, MeshStandardMaterial, BoxGeometry, Vector3 } from "three";
import { describe, expect, it, vi } from "vitest";
import { capabilitiesOf, parseCommand, type VehicleCommand, VehicleController } from "./control";
import { ControlPanel } from "./ControlPanel";
import { parseManifest } from "./manifest";
import { VehicleRig } from "./rig";

// A made-up car: other names than any real model, so nothing can depend on one.
const hinge = (node: string, axis: [number, number, number]) => ({ node, kind: "hinge", axis, openAngle: 1 });
const source = {
  schema: 1,
  id: "toy",
  name: "Oyuncak",
  front: "+z",
  parts: {
    "door.front_left": hinge("a", [0, -1, 0]),
    "door.front_right": hinge("b", [0, 1, 0]),
    hood: hinge("c", [-1, 0, 0]),
  },
  lamps: { headlights: ["l1", "r1"], tail: ["t"], "indicator.left": ["il"], "indicator.right": ["ir"] },
  unsupported: [],
  credit: null,
};
const manifest = parseManifest(JSON.stringify(source));

function ready(reduced = false) {
  const control = new VehicleController(() => reduced);
  control.attach(capabilitiesOf(manifest));
  return control;
}

const open = (control: VehicleController, target: Extract<VehicleCommand, { type: "set_opening" }>["target"], percent: number) =>
  control.execute({ type: "set_opening", target, percent });

/** Step in 16 ms frames until still; returns the sampled positions of `id`. */
function run(control: VehicleController, id: "door.front_left" | "hood" = "door.front_left", frames = 400) {
  const seen: number[] = [];
  let now = 1000;
  for (let i = 0; i < frames && control.isMoving(); i += 1) {
    control.step((now += 16));
    seen.push(control.position(id) * 100);
  }
  return seen;
}

describe("capabilities", () => {
  it("come from the manifest and from what the file really contains", () => {
    const all = capabilitiesOf(manifest);
    expect(all.openings).toEqual(["door.front_left", "door.front_right", "hood"]);
    expect(all.lights).toEqual(["headlights.low", "indicator.left", "indicator.right", "hazard"]);
    expect(all.steering).toBe(false);
    expect(capabilitiesOf(manifest, ["hood", "indicator.right"]).openings).not.toContain("hood");
    expect(capabilitiesOf(manifest, ["indicator.right"]).lights).not.toContain("hazard");
  });

  it("need an angle or a travel to move a part", () => {
    const flat = parseManifest(JSON.stringify({ ...source, parts: { hood: { node: "c", kind: "hinge", axis: [1, 0, 0] } } }));
    expect(capabilitiesOf(flat).openings).toEqual([]);
  });
});

describe("command contract", () => {
  it("accepts the six example requests", () => {
    const control = ready();
    const results = [
      open(control, "door.driver", 100),
      open(control, "door.all", 0),
      open(control, "door.passenger", 50),
      control.execute({ type: "set_light", light: "headlights.low", on: true }),
      open(control, "hood", 100),
      control.execute({ type: "reset" }),
    ];
    expect(results.every((result) => result.ok)).toBe(true);
  });

  it("resolves driver and passenger by the model's driver side", () => {
    const rhd = new VehicleController();
    rhd.attach(capabilitiesOf(parseManifest(JSON.stringify({ ...source, driverSide: "right" }))));
    expect(open(rhd, "door.driver", 100)).toEqual({ ok: true, changed: true, targets: ["door.front_right"] });
    expect(open(ready(), "door.driver", 100)).toMatchObject({ targets: ["door.front_left"] });
  });

  it("refuses what the model cannot do with a typed result and changes nothing", () => {
    const control = ready();
    const before = control.getState();
    expect(open(control, "trunk", 100)).toEqual({ ok: false, error: "unsupported", target: "trunk" });
    expect(open(control, "window.all", 50)).toEqual({ ok: false, error: "unsupported", target: "window.all" });
    expect(open(control, "door.rear_left", 50)).toMatchObject({ error: "unsupported" });
    expect(control.execute({ type: "set_light", light: "interior", on: true })).toMatchObject({ error: "unsupported" });
    expect(control.execute({ type: "set_steering", percent: 40 })).toMatchObject({ error: "unsupported" });
    expect(control.getState()).toBe(before);
  });

  it("validates percentages and unknown input instead of guessing", () => {
    for (const percent of [-1, 101, Number.NaN, Number.POSITIVE_INFINITY, "50"]) {
      expect(parseCommand({ type: "set_opening", target: "hood", percent })).toEqual({ ok: false, error: "invalid_value" });
    }
    for (const input of [null, "reset", [], { type: "start_engine" }, { type: "set_opening", target: "a", percent: 1 }, { type: "reset", force: true }]) {
      expect(parseCommand(input)).toEqual({ ok: false, error: "invalid_command" });
    }
    expect(open(ready(), "hood", 130)).toEqual({ ok: false, error: "invalid_value" });
  });

  it("answers not_ready without a model and keeps values across a reload", () => {
    const control = new VehicleController();
    expect(open(control, "hood", 50)).toEqual({ ok: false, error: "not_ready" });
    control.attach(capabilitiesOf(manifest));
    open(control, "hood", 50);
    control.detach();
    expect(control.execute({ type: "reset" })).toEqual({ ok: false, error: "not_ready" });
    control.attach(capabilitiesOf(manifest));
    expect(control.getState().openings.hood).toEqual({ current: 50, target: 50 });
  });
});

describe("movement", () => {
  it("keeps target and actual position apart and arrives smoothly in about a second", () => {
    const control = ready();
    open(control, "door.front_left", 100);
    expect(control.getState().openings["door.front_left"]).toEqual({ current: 0, target: 100 });
    const path = run(control);
    expect(path.at(-1)).toBe(100);
    expect(path.length * 16).toBeGreaterThan(500);
    expect(path.length * 16).toBeLessThan(1500);
    expect(path.every((value, i) => i === 0 || value >= (path[i - 1] ?? 0))).toBe(true);
    expect(Math.max(...path.map((value, i) => value - (path[i - 1] ?? 0)))).toBeLessThan(6);
  });

  it("turns round mid-way without a jump", () => {
    const control = ready();
    open(control, "door.front_left", 100);
    const first = run(control, "door.front_left", 18);
    const at = first.at(-1) ?? 0;
    expect(at).toBeGreaterThan(20);
    expect(at).toBeLessThan(90);
    open(control, "door.front_left", 0);
    expect(control.position("door.front_left") * 100).toBeCloseTo(at, 5);
    const back = run(control);
    expect(Math.abs((back[1] ?? 0) - at)).toBeLessThan(6);
    expect(Math.max(...back)).toBeLessThanOrEqual(100);
    expect(back.at(-1)).toBe(0);
  });

  it("moves both doors together and stops at a percentage", () => {
    const control = ready();
    open(control, "door.all", 40);
    run(control, "door.front_left", 20);
    expect(control.position("door.front_left")).toBeCloseTo(control.position("door.front_right"), 5);
    run(control);
    expect(control.getState().openings["door.front_right"]).toEqual({ current: 40, target: 40 });
  });

  it("does not restart for the same command again", () => {
    const control = ready();
    const listener = vi.fn();
    control.subscribe(listener);
    expect(open(control, "hood", 100)).toMatchObject({ changed: true });
    expect(open(control, "hood", 100)).toMatchObject({ changed: false });
    run(control, "hood");
    listener.mockClear();
    expect(open(control, "hood", 100)).toMatchObject({ changed: false });
    expect(control.isMoving()).toBe(false);
    expect(listener).not.toHaveBeenCalled();
  });

  it("never overshoots the ends, whatever the frame timing", () => {
    const control = ready();
    let now = 0;
    for (let i = 0; i < 600; i += 1) {
      if (i % 7 === 0) open(control, "door.front_left", (i / 7) % 2 === 0 ? 100 : 0);
      control.step((now += i % 5 === 0 ? 500 : 3));
      expect(control.position("door.front_left")).toBeGreaterThanOrEqual(0);
      expect(control.position("door.front_left")).toBeLessThanOrEqual(1);
    }
  });

  it("takes the target at once when hidden, becoming hidden, or with reduced motion", () => {
    const control = ready();
    open(control, "hood", 100);
    run(control, "hood", 5);
    control.setVisible(false);
    expect(control.getState().openings.hood).toEqual({ current: 100, target: 100 });
    open(control, "door.front_left", 30);
    expect(control.isMoving()).toBe(false);
    const calm = ready(true);
    open(calm, "hood", 100);
    expect(calm.position("hood")).toBe(1);
  });

  it("resets parts, lamps and camera", () => {
    const control = ready();
    open(control, "door.all", 100);
    control.execute({ type: "set_light", light: "hazard", on: true });
    control.execute({ type: "set_view", view: "rear" });
    control.cameraMoved();
    expect(control.getState().view).toBeNull();
    control.execute({ type: "reset" });
    run(control);
    const state = control.getState();
    expect(Object.values(state.openings).every((value) => value.current === 0 && value.target === 0)).toBe(true);
    expect(Object.values(state.lights).every((on) => !on)).toBe(true);
    expect(state.view).toBe("overview");
  });

  it("switches lamps, one indicator direction at a time", () => {
    const control = ready();
    const set = (light: "indicator.left" | "indicator.right" | "headlights.low", on: boolean) => control.execute({ type: "set_light", light, on });
    expect(set("headlights.low", true)).toMatchObject({ changed: true });
    expect(set("headlights.low", true)).toMatchObject({ changed: false });
    set("indicator.left", true);
    set("indicator.right", true);
    expect(control.getState().lights).toMatchObject({ "headlights.low": true, "indicator.left": false, "indicator.right": true });
  });
});

describe("rig", () => {
  it("poses parts about their own pivot and lights the manifest's materials", () => {
    const model = new Group();
    const door = new Mesh(new BoxGeometry(0.1, 1, 1), new MeshStandardMaterial({ name: "paint" }));
    door.name = "a";
    door.position.set(1, 0.5, 1);
    door.rotation.y = Math.PI;
    const lamp = new Mesh(new BoxGeometry(0.2, 0.1, 0.05), new MeshStandardMaterial({ name: "l1" }));
    const tail = new Mesh(new BoxGeometry(0.2, 0.1, 0.05), new MeshStandardMaterial({ name: "t" }));
    const indicator = new Mesh(new BoxGeometry(), new MeshStandardMaterial({ name: "il" }));
    model.add(door, lamp, tail, indicator);
    const rest = door.quaternion.clone();
    const rig = new VehicleRig(model, model, manifest, new Vector3(2, 1, 4));
    const control = ready(true);

    open(control, "door.front_left", 50);
    rig.apply(control, true);
    expect(door.quaternion.angleTo(rest)).toBeCloseTo(0.5, 5);
    expect(door.position.toArray()).toEqual([1, 0.5, 1]);
    open(control, "door.front_left", 0);
    rig.apply(control, true);
    expect(door.quaternion.angleTo(rest)).toBeCloseTo(0, 5);

    control.execute({ type: "set_light", light: "headlights.low", on: true });
    control.execute({ type: "set_light", light: "indicator.left", on: true });
    rig.apply(control, true);
    expect(lamp.material.emissive.getHex()).toBe(0xffffff);
    expect(tail.material.emissiveIntensity).toBeGreaterThan(0);
    expect(indicator.material.emissiveIntensity).toBeGreaterThan(0);
    rig.apply(control, false);
    expect(indicator.material.emissiveIntensity).toBe(0);
    control.execute({ type: "reset" });
    rig.apply(control, true);
    expect(lamp.material.emissiveIntensity).toBe(0);
    rig.dispose();
  });
});

describe("control panel", () => {
  it("shows only what the model has, says what it lacks and follows the state", async () => {
    const control = ready(true);
    render(<ControlPanel id="panel" control={control} />);
    expect(screen.getByRole("slider", { name: "Sürücü kapısı açıklığı" })).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Ön kapak açıklığı" })).toBeInTheDocument();
    expect(screen.queryByRole("slider", { name: /cam|Bagaj/ })).toBeNull();
    expect(screen.queryByRole("switch", { name: "İç aydınlatma" })).toBeNull();
    expect(screen.getByText(/Bu modelde yok:.*camlar.*bagaj/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Sürücü kapısı: aç" }));
    expect(control.getState().openings["door.front_left"]?.target).toBe(100);
    expect(screen.getByRole("button", { name: "Sürücü kapısı: kapat" })).toBeInTheDocument();

    // Keyboard only: the slider and the switch.
    screen.getByRole("slider", { name: "Yolcu kapısı açıklığı" }).focus();
    await userEvent.keyboard("{ArrowRight}{ArrowRight}");
    expect(control.getState().openings["door.front_right"]?.target).toBe(10);
    screen.getByRole("switch", { name: "Farlar" }).focus();
    await userEvent.keyboard(" ");
    expect(control.isLit("headlights.low")).toBe(true);

    // A command from elsewhere (a future voice command) shows up in the panel.
    act(() => {
      open(control, "hood", 60);
    });
    expect(screen.getByRole("slider", { name: "Ön kapak açıklığı" })).toHaveAttribute("aria-valuenow", "60");

    await userEvent.click(screen.getByRole("button", { name: "Başlangıca döndür" }));
    expect(screen.getByRole("slider", { name: "Ön kapak açıklığı" })).toHaveAttribute("aria-valuenow", "0");
    expect(screen.getByRole("switch", { name: "Farlar" })).not.toBeChecked();
  });
});
