/*
 * Answering the assistant's vehicle requests (protocol "vehicle/1"). Platform-free: the desktop
 * wires it to its local runtime; a future web session would wire it to a server. It can only run
 * the commands of the control contract on the on-screen simulation, through the same controller
 * as the manual panel, and it answers with what that controller said.
 */

import { parseCommand, type VehicleController, type VehicleResult } from "./control";

export const VEHICLE_PROTOCOL = "vehicle/1" as const;
const MAX_COMMANDS = 8;
const REMEMBERED = 64;

export interface VehicleAnswerState {
  ready: boolean;
  /** Whether the car is on screen now; if not, parts took their targets without animating. */
  visible: boolean;
  driver_side: "left" | "right";
  openings: Record<string, { current: number; target: number }>;
  lights: Record<string, boolean>;
  view: string | null;
}

export interface VehicleReply {
  protocol: typeof VEHICLE_PROTOCOL;
  vehicle_request_id: string;
  results: VehicleResult[];
  state: VehicleAnswerState;
}

export interface VehicleRequest {
  protocol: string;
  vehicle_request_id: string;
  commands: readonly unknown[];
}

const round = (value: number) => Math.round(value * 10) / 10;

function snapshot(control: VehicleController): VehicleAnswerState {
  const state = control.getState();
  return {
    ready: state.ready,
    visible: control.isVisible(),
    driver_side: state.capabilities.driverSide,
    openings: Object.fromEntries(
      Object.entries(state.openings).map(([id, value]) => [id, { current: round(value.current), target: value.target }]),
    ),
    lights: { ...state.lights },
    view: state.view,
  };
}

/**
 * Returns a function that applies one request exactly once: the same request id again gets the
 * first answer back without running anything. `null` = not a request of this protocol.
 */
export function createVehicleResponder(control: VehicleController): (request: VehicleRequest) => VehicleReply | null {
  const answered = new Map<string, VehicleReply>();
  return (request) => {
    if (request.protocol !== VEHICLE_PROTOCOL || request.commands.length > MAX_COMMANDS) return null;
    const known = answered.get(request.vehicle_request_id);
    if (known) return known;
    const results = request.commands.map((input): VehicleResult => {
      const parsed = parseCommand(input);
      return parsed.ok ? control.execute(parsed.command) : parsed;
    });
    const reply: VehicleReply = {
      protocol: VEHICLE_PROTOCOL,
      vehicle_request_id: request.vehicle_request_id,
      results,
      state: snapshot(control),
    };
    answered.set(request.vehicle_request_id, reply);
    const oldest = answered.keys().next().value;
    if (answered.size > REMEMBERED && oldest !== undefined) answered.delete(oldest);
    return reply;
  };
}
