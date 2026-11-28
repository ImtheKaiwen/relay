import { describe, expect, it } from "vitest";
import { capabilitiesOf, VehicleController } from "./control";
import { parseManifest } from "./manifest";
import { createVehicleResponder } from "./remote";

const hinge = (node: string) => ({ node, kind: "hinge", axis: [0, 1, 0], openAngle: 1 });
const manifest = parseManifest(
  JSON.stringify({
    schema: 1,
    id: "toy",
    name: "Oyuncak",
    front: "+z",
    parts: { "door.front_left": hinge("a"), "door.front_right": hinge("b"), hood: hinge("c") },
    lamps: { headlights: ["l"] },
    unsupported: [],
    credit: null,
  }),
);

function setup() {
  const control = new VehicleController();
  control.attach(capabilitiesOf(manifest));
  return { control, respond: createVehicleResponder(control) };
}

const request = (commands: unknown[], id = "veh-0123456789abcdef") => ({ protocol: "vehicle/1", vehicle_request_id: id, commands });
const driver = { type: "set_opening", target: "door.driver", percent: 100 };

describe("assistant requests", () => {
  it("run through the same controller as the panel and report actual versus target", () => {
    const { control, respond } = setup();
    control.execute({ type: "set_opening", target: "hood", percent: 40 }); // a manual change
    const reply = respond(request([driver, { type: "set_light", light: "headlights.low", on: true }]));
    expect(reply?.results).toEqual([
      { ok: true, changed: true, targets: ["door.front_left"] },
      { ok: true, changed: true, targets: ["headlights.low"] },
    ]);
    expect(reply?.state.openings["door.front_left"]).toEqual({ current: 0, target: 100 });
    expect(reply?.state.openings.hood?.target).toBe(40);
    expect(reply?.state.lights["headlights.low"]).toBe(true);
    expect(control.isMoving()).toBe(true);
  });

  it("answers a repeated request without running it again", () => {
    const { control, respond } = setup();
    const first = respond(request([driver]));
    control.execute({ type: "set_opening", target: "door.driver", percent: 0 });
    expect(respond(request([driver]))).toBe(first);
    expect(control.getState().openings["door.front_left"]?.target).toBe(0);
  });

  it("reports unsupported, invalid and not-ready per command and changes only what is valid", () => {
    const { control, respond } = setup();
    const reply = respond(
      request([{ type: "set_opening", target: "trunk", percent: 100 }, { type: "run_script", code: "x" }, driver]),
    );
    expect(reply?.results.map((r) => (r.ok ? "ok" : r.error))).toEqual(["unsupported", "invalid_command", "ok"]);
    control.detach();
    expect(respond(request([driver], "veh-1111111111111111"))?.results).toEqual([{ ok: false, error: "not_ready" }]);
  });

  it("says when the car is not on screen, and applies the target at once", () => {
    const { control, respond } = setup();
    control.setVisible(false);
    const reply = respond(request([driver]));
    expect(reply?.state.visible).toBe(false);
    expect(reply?.state.openings["door.front_left"]).toEqual({ current: 100, target: 100 });
  });

  it("only reports for an empty request and ignores other protocols or oversized lists", () => {
    const { respond } = setup();
    expect(respond(request([]))?.results).toEqual([]);
    expect(respond({ ...request([driver], "veh-2222222222222222"), protocol: "vehicle/2" })).toBeNull();
    expect(respond(request(Array.from({ length: 9 }, () => driver), "veh-3333333333333333"))).toBeNull();
  });
});
