/**
 * Audio pipeline tests with fake Web Audio / media devices (jsdom has none).
 * Real code under test: capture.ts, playback.ts, frame.ts and the AudioWorklet
 * script. Fake: getUserMedia, AudioContext, AudioWorkletNode and the render thread.
 * This is NOT a real microphone/speaker test (that is a separate manual smoke).
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { runInNewContext } from "node:vm";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CaptureError, startMicrophoneCapture } from "./capture";
import { decodeFrame, encodeFrame, FRAME_SAMPLES } from "./frame";
import { AudioPlayback } from "./playback";

// ----------------------------------------------------------------- fakes
class FakeTrack {
  stopped = false;
  stop() {
    this.stopped = true;
  }
}

class FakePort {
  onmessage: ((event: MessageEvent) => void) | null = null;
  sent: unknown[] = [];
  postMessage(message: unknown) {
    this.sent.push(message);
  }
}

class FakeSource {
  connected = false;
  stopped = false;
  buffer: unknown = null;
  startedAt = -1;
  onended: (() => void) | null = null;
  connect() {
    this.connected = true;
  }
  disconnect() {
    this.connected = false;
  }
  start(at: number) {
    this.startedAt = at;
  }
  stop() {
    this.stopped = true;
  }
}

let contexts: FakeAudioContext[] = [];
let forcedSampleRate: number | null = null;

class FakeAudioContext {
  sampleRate: number;
  currentTime = 0;
  closed = false;
  destination = {};
  sources: FakeSource[] = [];
  audioWorklet = { addModule: vi.fn().mockResolvedValue(undefined) };
  constructor(options: { sampleRate: number }) {
    this.sampleRate = forcedSampleRate ?? options.sampleRate;
    contexts.push(this);
  }
  createMediaStreamSource() {
    return new FakeSource();
  }
  createBuffer(_channels: number, length: number, rate: number) {
    const data = new Float32Array(length);
    return { duration: length / rate, getChannelData: () => data };
  }
  createBufferSource() {
    const source = new FakeSource();
    this.sources.push(source);
    return source;
  }
  close() {
    this.closed = true;
    return Promise.resolve();
  }
}

let lastNode: { port: FakePort; disconnected: boolean } | null = null;
class FakeWorkletNode {
  port = new FakePort();
  disconnected = false;
  constructor() {
    // eslint-disable-next-line @typescript-eslint/no-this-alias
    lastNode = this;
  }
  disconnect() {
    this.disconnected = true;
  }
}

let tracks: FakeTrack[] = [];
const getUserMedia = vi.fn();

beforeEach(() => {
  contexts = [];
  forcedSampleRate = null;
  lastNode = null;
  tracks = [new FakeTrack()];
  getUserMedia.mockReset();
  getUserMedia.mockResolvedValue({ getTracks: () => tracks });
  vi.stubGlobal("AudioContext", FakeAudioContext);
  vi.stubGlobal("AudioWorkletNode", FakeWorkletNode);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

// ----------------------------------------------------------------- capture
describe("microphone capture", () => {
  it("maps permission denial to MIC_DENIED without creating an audio context", async () => {
    getUserMedia.mockRejectedValue(new DOMException("no", "NotAllowedError"));
    await expect(startMicrophoneCapture(() => undefined, { current: 0 })).rejects.toMatchObject({
      code: "MIC_DENIED",
    });
    expect(contexts).toHaveLength(0);
  });

  it("maps a missing device to MIC_UNAVAILABLE", async () => {
    getUserMedia.mockRejectedValue(new DOMException("none", "NotFoundError"));
    const error: unknown = await startMicrophoneCapture(() => undefined, { current: 0 }).catch(
      (e: unknown) => e,
    );
    expect(error).toBeInstanceOf(CaptureError);
    expect((error as CaptureError).code).toBe("MIC_UNAVAILABLE");
  });

  it("requests echo cancellation and refuses a context that is not 16 kHz", async () => {
    forcedSampleRate = 48_000;
    await expect(startMicrophoneCapture(() => undefined, { current: 0 })).rejects.toMatchObject({
      code: "AUDIO_FORMAT_UNSUPPORTED",
    });
    const constraints = getUserMedia.mock.calls[0]?.[0] as { audio: Record<string, unknown> };
    expect(constraints.audio.echoCancellation).toBe(true);
    expect(tracks.every((t) => t.stopped)).toBe(true);
    expect(contexts[0]?.closed).toBe(true);
  });

  it("emits 20 ms PCM16 frames with increasing sequence and releases the device on stop", async () => {
    const frames: ArrayBuffer[] = [];
    const level = { current: 0 };
    const capture = await startMicrophoneCapture((f) => frames.push(f), level);
    const node = lastNode;
    expect(node).not.toBeNull();
    const pcm = new Int16Array(FRAME_SAMPLES).fill(1000);
    node?.port.onmessage?.({ data: { pcm: pcm.buffer, rms: 0.1 } } as MessageEvent);
    expect(level.current).toBeGreaterThan(0);
    node?.port.onmessage?.({ data: { pcm: new Int16Array(FRAME_SAMPLES).buffer, rms: 0 } } as MessageEvent);
    // Malformed (wrong length) frames are ignored, never forwarded.
    node?.port.onmessage?.({ data: { pcm: new Int16Array(10).buffer, rms: 0 } } as MessageEvent);
    expect(frames).toHaveLength(2);
    const first = decodeFrame(frames[0] as ArrayBuffer);
    const second = decodeFrame(frames[1] as ArrayBuffer);
    expect(first.pcm).toHaveLength(FRAME_SAMPLES);
    expect(second.sequence).toBe(first.sequence + 1);

    await capture.stop();
    expect(tracks.every((t) => t.stopped)).toBe(true);
    expect(contexts[0]?.closed).toBe(true);
    expect(node?.port.sent).toContain("stop");
    expect(level.current).toBe(0);
  });
});

// ----------------------------------------------------------------- playback
function frame(turnId: number, sequence = 0): ArrayBuffer {
  return encodeFrame(
    { sequence, turnId, timestampMs: sequence * 20, endOfStream: false },
    new Int16Array(FRAME_SAMPLES).fill(2000),
  );
}

describe("assistant playback", () => {
  it("schedules frames back to back on one timeline", () => {
    const playback = new AudioPlayback({ current: 0 });
    playback.enqueue(frame(1, 0));
    playback.enqueue(frame(1, 1));
    const ctx = contexts[0];
    expect(ctx?.sources).toHaveLength(2);
    expect(ctx?.sources[1]?.startedAt).toBeCloseTo(0.02, 5);
  });

  it("drops stale-turn frames and flushes when a newer turn starts (barge-in)", () => {
    const playback = new AudioPlayback({ current: 0 });
    playback.enqueue(frame(2));
    playback.enqueue(frame(1));
    expect(playback.dropped).toBe(1);
    const ctx = contexts[0];
    playback.enqueue(frame(3));
    expect(ctx?.sources[0]?.stopped).toBe(true);
    expect(ctx?.sources).toHaveLength(2);
  });

  it("bounds scheduled audio to about two seconds", () => {
    const playback = new AudioPlayback({ current: 0 });
    for (let i = 0; i < 150; i += 1) playback.enqueue(frame(1, i)); // 3 s offered
    const scheduled = contexts[0]?.sources.length ?? 0;
    expect(scheduled).toBeLessThanOrEqual(102);
    expect(playback.dropped).toBeGreaterThanOrEqual(48);
  });

  it("rejects malformed frames and flush() stops everything", async () => {
    const level = { current: 0 };
    const playback = new AudioPlayback(level);
    playback.enqueue(new ArrayBuffer(5));
    expect(playback.dropped).toBe(1);
    playback.enqueue(frame(1));
    expect(level.current).toBeGreaterThan(0);
    playback.flush();
    expect(contexts[0]?.sources.every((s) => s.stopped)).toBe(true);
    expect(level.current).toBe(0);
    await playback.close();
    expect(contexts[0]?.closed).toBe(true);
  });
});

// ----------------------------------------------------------------- worklet
describe("capture worklet (render thread)", () => {
  type ProcessorCtor = new () => { process: (inputs: Float32Array[][]) => boolean; port: FakePort };
  function loadWorklet() {
    const registered: ProcessorCtor[] = [];
    class AudioWorkletProcessor {
      port = new FakePort();
    }
    const source = readFileSync(resolve(__dirname, "../../../public/worklets/pcm-capture-worklet.js"), "utf8");
    runInNewContext(source, {
      AudioWorkletProcessor,
      registerProcessor: (_name: string, ctor: ProcessorCtor) => {
        registered.push(ctor);
      },
      Int16Array,
      Math,
    });
    const Processor = registered[0];
    if (!Processor) throw new Error("processor not registered");
    return new Processor();
  }

  it("packs 128-sample render quanta into exact 320-sample frames with clamping", () => {
    const processor = loadWorklet();
    const quantum = new Float32Array(128).fill(2); // out of range -> clamped
    for (let i = 0; i < 5; i += 1) processor.process([[quantum]]); // 640 samples
    const messages = processor.port.sent as { pcm: ArrayBuffer; rms: number }[];
    expect(messages).toHaveLength(2);
    const pcm = new Int16Array(messages[0]?.pcm ?? new ArrayBuffer(0));
    expect(pcm).toHaveLength(320);
    expect(pcm[0]).toBe(0x7fff);
    expect(messages[0]?.rms).toBeCloseTo(1, 5);
  });

  it("stops processing after a stop message", () => {
    const processor = loadWorklet();
    processor.port.onmessage?.({ data: "stop" } as MessageEvent);
    expect(processor.process([[new Float32Array(128)]])).toBe(false);
  });
});
