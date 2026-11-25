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
import { CaptureError, createCaptureClock, startMicrophoneCapture } from "./capture";
import { listAudioDevices } from "./devices";
import { loadAudioPrefs, saveAudioPrefs } from "../state/preferences";
import { decodeFrame, encodeFrame, FRAME_SAMPLES } from "./frame";
import { AudioPlayback } from "./playback";

// ----------------------------------------------------------------- fakes
class FakeTrack {
  stopped = false;
  muted = false;
  label = "Fake Mic";
  private listeners: (() => void)[] = [];
  stop() {
    this.stopped = true;
  }
  addEventListener(_type: string, listener: () => void) {
    this.listeners.push(listener);
  }
  /** Simulates unplugging the device / revoking permission. */
  end() {
    for (const listener of this.listeners) listener();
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
let initialContextState = "running";
let suspendForever = false;

class FakeAudioContext {
  sampleRate: number;
  currentTime = 0;
  closed = false;
  state: string = initialContextState;
  resume = vi.fn(() => {
    if (this.state === "suspended" && !suspendForever) this.state = "running";
    return Promise.resolve();
  });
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
  initialContextState = "running";
  suspendForever = false;
  lastNode = null;
  tracks = [new FakeTrack()];
  getUserMedia.mockReset();
  getUserMedia.mockResolvedValue({ getTracks: () => tracks, getAudioTracks: () => tracks });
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

  it("maps a missing selected device to MIC_DEVICE_MISSING and a busy one to MIC_UNAVAILABLE", async () => {
    getUserMedia.mockRejectedValue(new DOMException("none", "NotFoundError"));
    const missing: unknown = await startMicrophoneCapture(() => undefined, { current: 0 }).catch(
      (e: unknown) => e,
    );
    expect(missing).toBeInstanceOf(CaptureError);
    expect((missing as CaptureError).code).toBe("MIC_DEVICE_MISSING");
    getUserMedia.mockRejectedValue(new DOMException("busy", "NotReadableError"));
    await expect(startMicrophoneCapture(() => undefined, { current: 0 })).rejects.toMatchObject({
      code: "MIC_UNAVAILABLE",
    });
  });

  it("requests the chosen device exactly and honours the raw-audio setting", async () => {
    const chosen = await startMicrophoneCapture(
      () => undefined,
      { current: 0 },
      { deviceId: "dev-1", rawAudio: true },
    );
    await chosen.stop();
    const constraints = getUserMedia.mock.calls[0]?.[0] as { audio: Record<string, unknown> };
    expect(constraints.audio.deviceId).toEqual({ exact: "dev-1" });
    expect(constraints.audio.noiseSuppression).toBe(false);
    expect(constraints.audio.autoGainControl).toBe(false);
    expect(constraints.audio.echoCancellation).toBe(true);
    const fallback = await startMicrophoneCapture(() => undefined, { current: 0 });
    await fallback.stop();
    const defaults = getUserMedia.mock.calls[1]?.[0] as { audio: Record<string, unknown> };
    expect("deviceId" in defaults.audio).toBe(false);
    expect(defaults.audio.noiseSuppression).toBe(true);
  });

  it("detects an unplugged device and still releases everything on stop", async () => {
    const onEnded = vi.fn();
    const capture = await startMicrophoneCapture(() => undefined, { current: 0 }, { onEnded });
    tracks[0]?.end();
    expect(onEnded).toHaveBeenCalledWith("MIC_DISCONNECTED");
    await capture.stop();
    expect(tracks.every((t) => t.stopped)).toBe(true);
    tracks[0]?.end(); // after stop() the event is ignored
    expect(onEnded).toHaveBeenCalledTimes(1);
  });

  it("keeps sequence numbering across a device switch and counts refused frames", async () => {
    const clock = createCaptureClock();
    const frames: ArrayBuffer[] = [];
    const first = await startMicrophoneCapture(
      (f) => {
        frames.push(f);
        return true;
      },
      { current: 0 },
      { clock },
    );
    const pcm = () => new Int16Array(FRAME_SAMPLES).fill(500).buffer;
    lastNode?.port.onmessage?.({ data: { pcm: pcm(), rms: 0.05 } } as MessageEvent);
    await first.stop();
    let accept = false;
    const second = await startMicrophoneCapture(
      (f) => {
        frames.push(f);
        return accept;
      },
      { current: 0 },
      { clock },
    );
    lastNode?.port.onmessage?.({ data: { pcm: pcm(), rms: 0.05 } } as MessageEvent);
    accept = true;
    lastNode?.port.onmessage?.({ data: { pcm: pcm(), rms: 0.0 } } as MessageEvent);
    expect(frames.map((f) => decodeFrame(f).sequence)).toEqual([1, 2, 3]);
    const stats = second.stats();
    expect(stats.frames).toBe(2);
    expect(stats.dropped).toBe(1);
    expect(stats.signalSeen).toBe(true);
    expect(stats.silentMs).toBe(20);
    expect(stats.sampleRate).toBe(16000);
    expect(stats.deviceLabel).toBe("Fake Mic");
    await second.stop();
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

describe("capture hardening (WP-04.1)", () => {
  it("resumes a context that starts suspended so the worklet really runs", async () => {
    initialContextState = "suspended";
    const capture = await startMicrophoneCapture(() => undefined, { current: 0 });
    expect(contexts[0]?.resume).toHaveBeenCalled();
    expect(capture.stats().contextState).toBe("running");
    await capture.stop();
  });

  it("fails loudly (not silently) when the context stays suspended", async () => {
    initialContextState = "suspended";
    suspendForever = true;
    await expect(startMicrophoneCapture(() => undefined, { current: 0 })).rejects.toMatchObject({
      code: "AUDIO_SUSPENDED",
    });
    expect(tracks.every((t) => t.stopped)).toBe(true);
    expect(contexts[0]?.closed).toBe(true);
  });

  it("does not wait forever for an unanswered permission prompt and releases a late stream", async () => {
    let answer: (stream: unknown) => void = () => undefined;
    getUserMedia.mockReturnValue(
      new Promise((resolve) => {
        answer = resolve;
      }),
    );
    await expect(
      startMicrophoneCapture(() => undefined, { current: 0 }, { permissionTimeoutMs: 30 }),
    ).rejects.toMatchObject({ code: "MIC_PERMISSION_PENDING" });
    answer({ getTracks: () => tracks, getAudioTracks: () => tracks }); // the user finally clicked Allow
    await new Promise((resolve) => setTimeout(resolve, 5));
    expect(tracks.every((t) => t.stopped)).toBe(true); // microphone is not left open
    expect(contexts).toHaveLength(0);
  });

  it("uses an injected stream (synthetic self-test) without asking for the microphone", async () => {
    const stream = { getTracks: () => tracks, getAudioTracks: () => tracks };
    const capture = await startMicrophoneCapture(() => true, { current: 0 }, { stream: stream as never });
    expect(getUserMedia).not.toHaveBeenCalled();
    const pcm = new Int16Array(FRAME_SAMPLES).fill(8000);
    lastNode?.port.onmessage?.({ data: { pcm: pcm.buffer, rms: 0.2 } } as MessageEvent);
    const stats = capture.stats();
    expect(stats.frames).toBe(1);
    expect(stats.peak).toBeCloseTo(0.8, 5);
    expect(stats.signalSeen).toBe(true);
    await capture.stop();
  });

  it("reports a muted track so the UI can explain a silent device", async () => {
    if (tracks[0]) tracks[0].muted = true;
    const capture = await startMicrophoneCapture(() => undefined, { current: 0 });
    expect(capture.stats().trackMuted).toBe(true);
    await capture.stop();
  });
});

describe("assistant playback devices and lifecycle", () => {
  it("routes output with setSinkId when supported and falls back when refused", async () => {
    const setSinkId = vi.fn().mockResolvedValue(undefined);
    const proto = FakeAudioContext.prototype as unknown as { setSinkId?: typeof setSinkId };
    proto.setSinkId = setSinkId;
    try {
      const playback = new AudioPlayback({ current: 0 });
      expect(AudioPlayback.supportsSinkSelection()).toBe(true);
      playback.enqueue(frame(1));
      expect(await playback.setOutputDevice("spk-1")).toBe("selected");
      expect(setSinkId).toHaveBeenCalledWith("spk-1");
      setSinkId.mockRejectedValueOnce(new Error("gone"));
      expect(await playback.setOutputDevice("spk-2")).toBe("default");
      expect(playback.stats().outputRouting).toBe("default");
    } finally {
      delete proto.setSinkId;
    }
  });

  it("reports no sink selection support and stays on the Windows default output", async () => {
    expect(AudioPlayback.supportsSinkSelection()).toBe(false);
    const playback = new AudioPlayback({ current: 0 });
    expect(await playback.setOutputDevice("spk-1")).toBe("default");
  });

  it("counts a short mid-utterance gap as an underrun but not a new utterance", () => {
    const playback = new AudioPlayback({ current: 0 });
    playback.enqueue(frame(1, 0));
    const ctx = contexts[0];
    if (!ctx) throw new Error("no context");
    ctx.currentTime = 0.05; // 30 ms after the 20 ms frame ended
    playback.enqueue(frame(1, 1));
    expect(playback.stats().underruns).toBe(1);
    ctx.currentTime = 5; // long silence, next utterance
    playback.enqueue(frame(1, 2));
    expect(playback.stats().underruns).toBe(1);
  });

  it("does not play late frames after close; flush leaves nothing for the next session", async () => {
    const playback = new AudioPlayback({ current: 0 });
    playback.enqueue(frame(1));
    playback.flush();
    expect(playback.stats().queuedSeconds).toBe(0);
    await playback.close();
    playback.enqueue(frame(1, 5));
    expect(playback.stats().dropped).toBe(1);
    expect(contexts).toHaveLength(1);
  });
});

describe("device list and preferences", () => {
  it("lists devices, hides system aliases and flags hidden labels before permission", async () => {
    const devices = [
      { kind: "audioinput", deviceId: "default", label: "" },
      { kind: "audioinput", deviceId: "m1", label: "" },
      { kind: "audiooutput", deviceId: "s1", label: "" },
    ] as MediaDeviceInfo[];
    const list = await listAudioDevices({ enumerateDevices: () => Promise.resolve(devices) });
    expect(list.inputs).toEqual([{ id: "m1", label: "Mikrofon 1" }]);
    expect(list.outputs).toEqual([{ id: "s1", label: "Hoparlör 1" }]);
    expect(list.labelsHidden).toBe(true);
    const named = await listAudioDevices({
      enumerateDevices: () =>
        Promise.resolve([{ kind: "audioinput", deviceId: "m1", label: "USB Mic" } as MediaDeviceInfo]),
    });
    expect(named.labelsHidden).toBe(false);
    expect(named.inputs[0]?.label).toBe("USB Mic");
  });

  it("survives a missing mediaDevices API and corrupt stored preferences", async () => {
    expect(await listAudioDevices(undefined as never)).toEqual({
      inputs: [],
      outputs: [],
      labelsHidden: true,
    });
    window.localStorage.setItem("relay.audio.v1", "{not json");
    expect(loadAudioPrefs()).toEqual({ micDeviceId: null, speakerDeviceId: null, rawAudio: false });
    saveAudioPrefs({ micDeviceId: "m1", speakerDeviceId: null, rawAudio: true });
    expect(loadAudioPrefs()).toEqual({ micDeviceId: "m1", speakerDeviceId: null, rawAudio: true });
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
