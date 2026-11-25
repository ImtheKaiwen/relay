/**
 * Microphone capture via AudioWorklet. Frames go straight to the transport
 * callback; only a coarse level is kept in a mutable ref for the orb (no React
 * render per 20 ms frame, 07 §5). Stopping releases every media track (PRD-011).
 *
 * One capture feeds every consumer (Gateway and, in the runtime, the emotion worker): the runtime
 * fans the same frames out, so the app never opens a second microphone.
 */
import { processingConstraints } from "./devices";
import { encodeFrame, FRAME_SAMPLES, SAMPLE_RATE_HZ } from "./frame";

export type CaptureErrorCode =
  | "MIC_DENIED"
  | "MIC_UNAVAILABLE"
  | "MIC_DEVICE_MISSING"
  | "MIC_DISCONNECTED"
  | "MIC_PERMISSION_PENDING"
  | "AUDIO_SUSPENDED"
  | "AUDIO_FORMAT_UNSUPPORTED";

export class CaptureError extends Error {
  constructor(readonly code: CaptureErrorCode) {
    super(code);
    this.name = "CaptureError";
  }
}

export interface LevelRef {
  current: number;
}

/** Shared sequence/timestamp origin so a device switch does not restart numbering. */
export interface CaptureClock {
  sequence: number;
  startedAt: number;
}

export function createCaptureClock(): CaptureClock {
  return { sequence: 0, startedAt: performance.now() };
}

export interface CaptureStats {
  frames: number;
  /** Frames the transport refused (backpressure) - counted, never queued unboundedly. */
  dropped: number;
  /** Largest gap between two consecutive frames (nominal 20 ms), a scheduling-jitter indicator. */
  maxGapMs: number;
  /** True once any frame carried a non-silent signal. */
  signalSeen: boolean;
  /** Milliseconds of continuous near-silence at the end (0 while sound is present). */
  silentMs: number;
  sampleRate: number;
  deviceLabel: string;
  /** Highest level seen (0..1, same scale as the level meter). */
  peak: number;
  /** AudioContext state; anything but "running" means the worklet is not being processed. */
  contextState: string;
  /** The browser reports the track as muted (OS/driver delivers no samples). */
  trackMuted: boolean;
}

export interface MicrophoneCapture {
  stop(): Promise<void>;
  stats(): CaptureStats;
}

export interface CaptureOptions {
  deviceId?: string | null;
  rawAudio?: boolean;
  clock?: CaptureClock;
  /** Called once if the device disappears (unplugged / revoked) while capturing. */
  onEnded?: (code: CaptureErrorCode) => void;
  /** Use this stream instead of asking for the microphone (the synthetic self-test only). */
  stream?: MediaStream;
  /** How long to wait for the permission prompt to be answered. */
  permissionTimeoutMs?: number;
}

const SILENCE_RMS = 0.002;
const PERMISSION_TIMEOUT_MS = 20_000;

/** A 220 Hz tone as a MediaStream: exercises the whole capture path without any microphone. */
export function createSyntheticToneStream(): { stream: MediaStream; close: () => Promise<void> } {
  const context = new AudioContext();
  const oscillator = context.createOscillator();
  oscillator.frequency.value = 220;
  const destination = context.createMediaStreamDestination();
  oscillator.connect(destination);
  oscillator.start();
  return {
    stream: destination.stream,
    close: async () => {
      oscillator.stop();
      await context.close().catch(() => undefined);
    },
  };
}

export async function startMicrophoneCapture(
  onFrame: (frame: ArrayBuffer) => unknown,
  level: LevelRef,
  options: CaptureOptions = {},
): Promise<MicrophoneCapture> {
  const clock = options.clock ?? createCaptureClock();
  let stream: MediaStream;
  if (options.stream) {
    stream = options.stream;
  } else {
    // The prompt can stay unanswered (or hidden); never leave the UI waiting silently.
    const request = navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        ...processingConstraints(options.rawAudio === true),
        ...(options.deviceId ? { deviceId: { exact: options.deviceId } } : {}),
      },
      video: false,
    });
    let timer: ReturnType<typeof setTimeout> | undefined;
    const timeout = new Promise<never>((_, reject) => {
      timer = setTimeout(() => {
        reject(new CaptureError("MIC_PERMISSION_PENDING"));
      }, options.permissionTimeoutMs ?? PERMISSION_TIMEOUT_MS);
    });
    try {
      stream = await Promise.race([request, timeout]);
    } catch (error) {
      if (error instanceof CaptureError) {
        // A late answer must not leave the microphone open.
        void request
          .then((late) => {
            for (const track of late.getTracks()) track.stop();
          })
          .catch(() => undefined);
        throw error;
      }
      const name = error instanceof DOMException ? error.name : "";
      if (name === "NotAllowedError" || name === "SecurityError") throw new CaptureError("MIC_DENIED");
      if (name === "OverconstrainedError" || name === "NotFoundError") {
        throw new CaptureError("MIC_DEVICE_MISSING");
      }
      throw new CaptureError("MIC_UNAVAILABLE");
    } finally {
      clearTimeout(timer);
    }
  }
  const releaseTracks = () => {
    for (const track of stream.getTracks()) track.stop();
  };
  let context: AudioContext;
  try {
    context = new AudioContext({ sampleRate: SAMPLE_RATE_HZ, latencyHint: "interactive" });
  } catch {
    releaseTracks();
    throw new CaptureError("AUDIO_FORMAT_UNSUPPORTED");
  }
  try {
    // The wire contract is 16 kHz mono PCM16; never label other rates as 16 kHz.
    if (context.sampleRate !== SAMPLE_RATE_HZ) throw new Error("sample rate mismatch");
    await context.audioWorklet.addModule("/worklets/pcm-capture-worklet.js");
    // A suspended context never calls the worklet: no frames, a dead level meter, no error.
    await context.resume();
  } catch {
    releaseTracks();
    await context.close().catch(() => undefined);
    throw new CaptureError("AUDIO_FORMAT_UNSUPPORTED");
  }
  if (context.state !== "running") {
    releaseTracks();
    await context.close().catch(() => undefined);
    throw new CaptureError("AUDIO_SUSPENDED");
  }
  const source = context.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(context, "relay-pcm-capture", {
    numberOfInputs: 1,
    numberOfOutputs: 0,
    channelCount: 1,
  });
  const stats: CaptureStats = {
    frames: 0,
    dropped: 0,
    maxGapMs: 0,
    signalSeen: false,
    silentMs: 0,
    sampleRate: context.sampleRate,
    deviceLabel: stream.getAudioTracks()[0]?.label ?? "",
    peak: 0,
    contextState: context.state,
    trackMuted: stream.getAudioTracks()[0]?.muted === true,
  };
  let lastFrameAt = 0;
  let stopped = false;
  node.port.onmessage = (event: MessageEvent<{ pcm: ArrayBuffer; rms: number }>) => {
    const pcm = new Int16Array(event.data.pcm);
    if (pcm.length !== FRAME_SAMPLES) return;
    const now = performance.now();
    if (lastFrameAt > 0) stats.maxGapMs = Math.max(stats.maxGapMs, now - lastFrameAt);
    lastFrameAt = now;
    level.current = Math.min(1, event.data.rms * 4);
    stats.peak = Math.max(stats.peak, level.current);
    stats.frames += 1;
    if (event.data.rms >= SILENCE_RMS) {
      stats.signalSeen = true;
      stats.silentMs = 0;
    } else {
      stats.silentMs += 20;
    }
    clock.sequence += 1;
    const accepted = onFrame(
      encodeFrame(
        {
          sequence: clock.sequence,
          turnId: 0,
          timestampMs: Math.round(now - clock.startedAt),
          endOfStream: false,
        },
        pcm,
      ),
    );
    if (accepted === false) stats.dropped += 1;
  };
  source.connect(node);
  // Unplugging or revoking the device ends the track without any exception.
  for (const track of stream.getAudioTracks()) {
    track.addEventListener("mute", () => {
      stats.trackMuted = true;
    });
    track.addEventListener("unmute", () => {
      stats.trackMuted = false;
    });
    track.addEventListener("ended", () => {
      if (!stopped) options.onEnded?.("MIC_DISCONNECTED");
    });
  }

  return {
    stats: () => ({ ...stats, contextState: context.state }),
    async stop() {
      stopped = true;
      node.port.postMessage("stop");
      node.port.onmessage = null;
      source.disconnect();
      node.disconnect();
      releaseTracks();
      level.current = 0;
      await context.close();
    },
  };
}
