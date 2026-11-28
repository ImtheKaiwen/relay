import { createVehicleResponder, type VehicleController } from "@relay/vehicle";
import { useEffect, useRef } from "react";
import type { RuntimeController } from "../../app/useRuntime";

/**
 * The assistant's vehicle requests, answered by the same controller the manual panel uses. It
 * runs outside React rendering, so it works whichever page is showing. A request of a session
 * that is not the current one is not applied.
 */
export function useVehicleCommands(runtime: RuntimeController, control: VehicleController): void {
  const { getClient, setVehicleHandler } = runtime;
  const session = useRef(runtime.state.sessionId);
  useEffect(() => {
    session.current = runtime.state.sessionId;
  }, [runtime.state.sessionId]);

  useEffect(() => {
    const respond = createVehicleResponder(control);
    setVehicleHandler((event) => {
      const sessionId = event.session_id;
      if (!sessionId || (session.current !== null && session.current !== sessionId)) return;
      const reply = respond(event.payload);
      if (!reply) return;
      void getClient()
        ?.request("vehicle.result", { ...reply, session_id: sessionId })
        .catch(() => undefined); // the runtime times out and reports the outcome as unknown
    });
    return () => {
      setVehicleHandler(null);
    };
  }, [control, getClient, setVehicleHandler]);
}
