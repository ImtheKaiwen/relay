/**
 * Runtime controller: waits for the Rust-supervised sidecar, obtains the per-run
 * loopback port + token from the host, authenticates the WebSocket and feeds
 * events into the live reducer. Reconnects with bounded exponential backoff.
 */
import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import type { DesktopHostClient, RuntimeStatus } from "../shared/api/hostClient";
import type { RuntimeEvent } from "../shared/api/contracts";
import { RuntimeClient } from "../shared/api/runtimeClient";
import { initialLiveState, liveReducer } from "../features/voice/sessionReducer";

export type VehicleEvent = Extract<RuntimeEvent, { type: "vehicle.command" }>;

const MAX_ATTEMPTS = 10;
const BASE_DELAY_MS = 500;
const MAX_DELAY_MS = 4000;

export function useRuntime(host: DesktopHostClient) {
  const [state, dispatch] = useReducer(liveReducer, initialLiveState);
  const [runtimeStatus, setRuntimeStatus] = useState<RuntimeStatus | null>(null);
  const [generation, setGeneration] = useState(0);
  const clientRef = useRef<RuntimeClient | null>(null);
  const audioHandlerRef = useRef<((frame: ArrayBuffer) => void) | null>(null);
  const vehicleHandlerRef = useRef<((event: VehicleEvent) => void) | null>(null);

  useEffect(() => {
    const life = { stopped: false };
    const cancelled = () => life.stopped;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempts = 0;

    const schedule = () => {
      attempts += 1;
      if (attempts >= MAX_ATTEMPTS) {
        dispatch({ type: "connection", state: "unavailable" });
        return;
      }
      const delay = Math.min(MAX_DELAY_MS, BASE_DELAY_MS * 2 ** attempts);
      timer = setTimeout(() => void boot(), delay);
    };

    const boot = async () => {
      if (cancelled()) return;
      if (host.kind === "mock") {
        setRuntimeStatus(await host.runtimeStatus());
        dispatch({ type: "connection", state: "unavailable" });
        return;
      }
      dispatch({ type: "connection", state: "connecting" });
      let status: RuntimeStatus;
      try {
        status = await host.runtimeStatus();
      } catch {
        schedule();
        return;
      }
      if (cancelled()) return;
      setRuntimeStatus(status);
      if (status.state === "failed") {
        dispatch({ type: "connection", state: "unavailable" });
        return;
      }
      if (status.state !== "healthy") {
        schedule();
        return;
      }
      const connection = await host.runtimeConnection().catch(() => null);
      if (!connection || cancelled()) {
        schedule();
        return;
      }
      const client = new RuntimeClient({
        url: connection.url ?? `ws://127.0.0.1:${connection.port}/`,
        token: connection.token,
        onEvent: (event) => {
          // Handled at once, not through rendering: it needs an answer.
          if (event.type === "vehicle.command") vehicleHandlerRef.current?.(event);
          else dispatch({ type: "event", event });
        },
        onAudio: (frame) => audioHandlerRef.current?.(frame),
        onState: (clientState) => {
          if (cancelled()) return;
          if (clientState === "auth_failed") {
            dispatch({ type: "connection", state: "auth_failed" });
            host.sessionLost?.();
          }
          if (clientState === "closed" && clientRef.current === client) {
            clientRef.current = null;
            dispatch({ type: "connection", state: "disconnected" });
            schedule();
          }
        },
      });
      try {
        await client.connect();
      } catch (error) {
        if (error instanceof Error && error.message === "LOCAL_AUTH_FAILED") return;
        schedule();
        return;
      }
      if (cancelled()) {
        client.close();
        return;
      }
      attempts = 0;
      clientRef.current = client;
      dispatch({ type: "connection", state: "open" });
      void client.request("catalog.get", {}).catch(() => undefined);
      void client.request("tasks.list", {}).catch(() => undefined);
    };

    void boot();
    return () => {
      life.stopped = true;
      if (timer) clearTimeout(timer);
      const client = clientRef.current;
      clientRef.current = null;
      client?.close();
    };
  }, [host, generation]);

  const getClient = useCallback(() => clientRef.current, []);
  const reconnect = useCallback(() => {
    setGeneration((g) => g + 1);
  }, []);
  /** Ask the runtime for a fresh catalog (it also pushes one when the credential changes). */
  const refreshCatalog = useCallback(() => {
    void clientRef.current?.request("catalog.get", {}).catch(() => undefined);
  }, []);
  const setAudioHandler = useCallback((handler: ((frame: ArrayBuffer) => void) | null) => {
    audioHandlerRef.current = handler;
  }, []);

  const setVehicleHandler = useCallback((handler: ((event: VehicleEvent) => void) | null) => {
    vehicleHandlerRef.current = handler;
  }, []);

  return { state, dispatch, runtimeStatus, getClient, reconnect, setAudioHandler, refreshCatalog, setVehicleHandler };
}

export type RuntimeController = ReturnType<typeof useRuntime>;
