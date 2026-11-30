/**
 * Authenticated loopback WebSocket client for the Python runtime.
 *
 * - Auth-first-frame: nothing else is sent until `auth.ok` arrives (04 §4).
 * - The token lives only in this instance (never in the URL, storage or logs).
 * - Request/response correlation by `request_id`, bounded pending map, timeouts.
 * - Monotonic `sequence` guard: duplicate/out-of-order events are dropped.
 * - Audio send is skipped under socket backpressure instead of queueing unbounded.
 */
import {
  type CommandPayloads,
  type CommandType,
  ContractError,
  decodeEvent,
  encodeCommand,
  type EventPayloads,
  type RuntimeEvent,
} from "./contracts";

export type RuntimeClientState = "idle" | "connecting" | "open" | "closed" | "auth_failed";

export type CommandResult = EventPayloads["command.result"];

export interface RuntimeClientOptions {
  url: string;
  token: string;
  onEvent: (event: RuntimeEvent) => void;
  onAudio?: (frame: ArrayBuffer) => void;
  onState?: (state: RuntimeClientState, closeCode?: number) => void;
  webSocketImpl?: typeof WebSocket;
  authTimeoutMs?: number;
  requestTimeoutMs?: number;
}

const MAX_PENDING = 64;
const MAX_BUFFERED_AUDIO_BYTES = 64 * 1024;
export const CLOSE_AUTH_FAILED = 4401;

interface Pending {
  resolve: (result: CommandResult) => void;
  reject: (error: Error) => void;
  timer: ReturnType<typeof setTimeout>;
}

/** The desktop's loopback sidecar, or - in a browser - the backend that served this page. */
export function isAllowedRuntimeUrl(url: string, page: { protocol: string; host: string } = window.location): boolean {
  if (/^ws:\/\/127\.0\.0\.1:\d{1,5}\/$/.test(url)) return true;
  const secure = page.protocol === "https:" ? "wss:" : "ws:";
  // Plain ws only where the page itself is plain http, which the server allows for localhost.
  if (page.protocol !== "https:" && !/^(localhost|127\.0\.0\.1)(:\d+)?$/.test(page.host)) return false;
  return url === `${secure}//${page.host}/relay/ws`;
}

export class RuntimeClient {
  private ws: WebSocket | null = null;
  private state: RuntimeClientState = "idle";
  private counter = 0;
  private lastSequence = -1;
  private readonly pending = new Map<string, Pending>();
  decodeErrors = 0;
  droppedEvents = 0;
  droppedAudioFrames = 0;

  constructor(private readonly options: RuntimeClientOptions) {
    if (!isAllowedRuntimeUrl(options.url)) {
      throw new Error("runtime URL must be the loopback sidecar or this page's own backend");
    }
  }

  get currentState(): RuntimeClientState {
    return this.state;
  }

  private setState(state: RuntimeClientState, code?: number): void {
    this.state = state;
    this.options.onState?.(state, code);
  }

  connect(): Promise<void> {
    if (this.ws) return Promise.reject(new Error("already connected"));
    const Impl = this.options.webSocketImpl ?? WebSocket;
    const ws = new Impl(this.options.url);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    this.setState("connecting");
    return new Promise<void>((resolve, reject) => {
      const authTimer = setTimeout(() => {
        reject(new Error("AUTH_TIMEOUT"));
        ws.close();
      }, this.options.authTimeoutMs ?? 5000);
      let authenticated = false;

      ws.onopen = () => {
        ws.send(encodeCommand("auth", { token: this.options.token }, this.nextId()));
      };
      ws.onmessage = (message: MessageEvent) => {
        if (message.data instanceof ArrayBuffer) {
          if (authenticated) this.options.onAudio?.(message.data);
          return;
        }
        if (typeof message.data !== "string") return;
        let event: RuntimeEvent;
        try {
          event = decodeEvent(message.data);
        } catch (error) {
          if (error instanceof ContractError) this.decodeErrors += 1;
          return; // fail closed: malformed frames are ignored
        }
        if (event.sequence <= this.lastSequence) {
          this.droppedEvents += 1;
          return;
        }
        this.lastSequence = event.sequence;
        if (!authenticated) {
          if (event.type !== "auth.ok") return;
          authenticated = true;
          clearTimeout(authTimer);
          this.setState("open");
          resolve();
          return;
        }
        if (event.type === "command.result" && event.payload.request_id) {
          const pending = this.pending.get(event.payload.request_id);
          if (pending) {
            clearTimeout(pending.timer);
            this.pending.delete(event.payload.request_id);
            pending.resolve(event.payload);
            return;
          }
        }
        this.options.onEvent(event);
      };
      ws.onclose = (close: CloseEvent) => {
        clearTimeout(authTimer);
        this.failPending(new Error("CONNECTION_CLOSED"));
        this.ws = null;
        if (!authenticated) {
          this.setState(close.code === CLOSE_AUTH_FAILED ? "auth_failed" : "closed", close.code);
          reject(new Error(close.code === CLOSE_AUTH_FAILED ? "LOCAL_AUTH_FAILED" : "CONNECTION_CLOSED"));
          return;
        }
        this.setState("closed", close.code);
      };
      ws.onerror = () => {
        // onclose follows; nothing sensitive is logged here.
      };
    });
  }

  request<K extends CommandType>(
    type: K,
    payload: CommandPayloads[K],
    timeoutMs = this.options.requestTimeoutMs ?? 5000,
  ): Promise<CommandResult> {
    const ws = this.ws;
    if (!ws || this.state !== "open") return Promise.reject(new Error("NOT_CONNECTED"));
    if (this.pending.size >= MAX_PENDING) return Promise.reject(new Error("TOO_MANY_PENDING"));
    const requestId = this.nextId();
    return new Promise<CommandResult>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(requestId);
        reject(new Error("REQUEST_TIMEOUT"));
      }, timeoutMs);
      this.pending.set(requestId, { resolve, reject, timer });
      ws.send(encodeCommand(type, payload, requestId));
    });
  }

  /** Returns false when the frame was dropped (not connected or socket backpressure). */
  sendAudio(frame: ArrayBuffer): boolean {
    const ws = this.ws;
    if (!ws || this.state !== "open") return false;
    if (ws.bufferedAmount > MAX_BUFFERED_AUDIO_BYTES) {
      this.droppedAudioFrames += 1;
      return false;
    }
    ws.send(frame);
    return true;
  }

  close(): void {
    this.failPending(new Error("CONNECTION_CLOSED"));
    this.ws?.close(1000, "client closing");
    this.ws = null;
    this.setState("closed");
  }

  private failPending(error: Error): void {
    for (const [id, pending] of this.pending) {
      clearTimeout(pending.timer);
      pending.reject(error);
      this.pending.delete(id);
    }
  }

  private nextId(): string {
    this.counter += 1;
    return `ui-${this.counter}`;
  }
}
