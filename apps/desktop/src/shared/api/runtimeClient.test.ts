import { afterEach, describe, expect, it, vi } from "vitest";
import { RuntimeClient } from "./runtimeClient";
import type { RuntimeEvent } from "./contracts";

class FakeSocket {
  static last: FakeSocket | null = null;
  binaryType = "blob";
  bufferedAmount = 0;
  sent: (string | ArrayBuffer)[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((m: { data: unknown }) => void) | null = null;
  onclose: ((c: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(readonly url: string) {
    FakeSocket.last = this;
  }
  send(data: string | ArrayBuffer): void {
    this.sent.push(data);
  }
  close(code = 1000): void {
    this.onclose?.({ code });
  }
  emit(event: Record<string, unknown>): void {
    this.onmessage?.({ data: JSON.stringify(event) });
  }
}

let seq = 0;
function event(type: string, payload: Record<string, unknown>, sequence?: number): Record<string, unknown> {
  seq += 1;
  return {
    schema_version: "1.0",
    event_id: `evt-${seq}`,
    session_id: null,
    turn_id: null,
    sequence: sequence ?? seq,
    timestamp_utc: "2026-11-23T14:00:00Z",
    type,
    payload,
  };
}

const TOKEN = "a".repeat(64);

function makeClient(onEvent: (e: RuntimeEvent) => void = () => undefined) {
  return new RuntimeClient({
    url: "ws://127.0.0.1:5000/",
    token: TOKEN,
    onEvent,
    webSocketImpl: FakeSocket as unknown as typeof WebSocket,
    authTimeoutMs: 1000,
    requestTimeoutMs: 50,
  });
}

async function connected(onEvent?: (e: RuntimeEvent) => void) {
  const client = makeClient(onEvent);
  const promise = client.connect();
  const socket = FakeSocket.last!;
  socket.onopen?.();
  socket.emit(event("auth.ok", { connection_id: "c1", protocol_version: "1.0" }));
  await promise;
  return { client, socket };
}

afterEach(() => {
  vi.useRealTimers();
});

describe("RuntimeClient", () => {
  it("refuses non-loopback URLs", () => {
    expect(
      () =>
        new RuntimeClient({ url: "ws://0.0.0.0:5000/", token: TOKEN, onEvent: () => undefined }),
    ).toThrow();
    expect(
      () =>
        new RuntimeClient({ url: `ws://127.0.0.1:5000/?token=${TOKEN}`, token: TOKEN, onEvent: () => undefined }),
    ).toThrow();
  });

  it("sends auth as the very first frame and nothing before auth.ok", async () => {
    const client = makeClient();
    const promise = client.connect();
    const socket = FakeSocket.last!;
    socket.onopen?.();
    expect(socket.sent).toHaveLength(1);
    const first = JSON.parse(socket.sent[0] as string) as { type: string; payload: { token: string } };
    expect(first.type).toBe("auth");
    expect(first.payload.token).toBe(TOKEN);
    expect(socket.url).not.toContain(TOKEN);
    await expect(client.request("tasks.list", {})).rejects.toThrow("NOT_CONNECTED");
    expect(client.sendAudio(new ArrayBuffer(8))).toBe(false);
    socket.emit(event("auth.ok", { connection_id: "c1", protocol_version: "1.0" }));
    await promise;
    expect(client.currentState).toBe("open");
  });

  it("reports auth failure distinctly", async () => {
    const client = makeClient();
    const promise = client.connect();
    FakeSocket.last!.onopen?.();
    FakeSocket.last!.close(4401);
    await expect(promise).rejects.toThrow("LOCAL_AUTH_FAILED");
    expect(client.currentState).toBe("auth_failed");
  });

  it("correlates command results by request id and times out", async () => {
    const { client, socket } = await connected();
    const result = client.request("tasks.list", {});
    const sent = JSON.parse(socket.sent.at(-1) as string) as { request_id: string };
    socket.emit(event("command.result", { request_id: sent.request_id, ok: true, error_code: null }));
    await expect(result).resolves.toMatchObject({ ok: true });
    await expect(client.request("runtime.ping", {})).rejects.toThrow("REQUEST_TIMEOUT");
  });

  it("drops duplicate/out-of-order and malformed events", async () => {
    const events: RuntimeEvent[] = [];
    const { client, socket } = await connected((e) => events.push(e));
    socket.emit(event("runtime.health", { component: "runtime", status: "healthy", code: null }, 100));
    socket.emit(event("runtime.health", { component: "runtime", status: "healthy", code: null }, 100));
    socket.emit(event("runtime.health", { component: "runtime", status: "healthy", code: null }, 50));
    socket.onmessage?.({ data: "{broken" });
    socket.emit(event("error.public", { code: "X", recoverable: true, message_key: "k", traceback: "..." }, 101));
    expect(events).toHaveLength(1);
    expect(client.droppedEvents).toBe(2);
    expect(client.decodeErrors).toBe(2);
  });

  it("drops audio under socket backpressure instead of queueing", async () => {
    const { client, socket } = await connected();
    expect(client.sendAudio(new ArrayBuffer(16))).toBe(true);
    socket.bufferedAmount = 1_000_000;
    expect(client.sendAudio(new ArrayBuffer(16))).toBe(false);
    expect(client.droppedAudioFrames).toBe(1);
  });
});
