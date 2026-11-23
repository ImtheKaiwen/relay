/**
 * Microphone capture via AudioWorklet. Frames go straight to the transport
 * callback; only a coarse level is kept in a mutable ref for the orb (no React
 * render per 20 ms frame, 07 §5). Stopping releases every media track (PRD-011).
 */
import { encodeFrame, FRAME_SAMPLES, SAMPLE_RATE_HZ } from "./frame";

export type CaptureErrorCode = "MIC_DENIED" | "MIC_UNAVAILABLE" | "AUDIO_FORMAT_UNSUPPORTED";

export class CaptureError extends Error {
  constructor(readonly code: CaptureErrorCode) {
    super(code);
    this.name = "CaptureError";
  }
}

export interface LevelRef {
  current: number;
}

export interface MicrophoneCapture {
  stop(): Promise<void>;
}

export async function startMicrophoneCapture(
  onFrame: (frame: ArrayBuffer) => void,
  level: LevelRef,
): Promise<MicrophoneCapture> {
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      video: false,
    });
  } catch (error) {
    const name = error instanceof DOMException ? error.name : "";
    throw new CaptureError(name === "NotAllowedError" ? "MIC_DENIED" : "MIC_UNAVAILABLE");
  }
  let context: AudioContext;
  try {
    context = new AudioContext({ sampleRate: SAMPLE_RATE_HZ, latencyHint: "interactive" });
  } catch {
    for (const track of stream.getTracks()) track.stop();
    throw new CaptureError("AUDIO_FORMAT_UNSUPPORTED");
  }
  try {
    // The wire contract is 16 kHz mono PCM16; never label other rates as 16 kHz.
    if (context.sampleRate !== SAMPLE_RATE_HZ) throw new Error("sample rate mismatch");
    await context.audioWorklet.addModule("/worklets/pcm-capture-worklet.js");
  } catch {
    for (const track of stream.getTracks()) track.stop();
    await context.close().catch(() => undefined);
    throw new CaptureError("AUDIO_FORMAT_UNSUPPORTED");
  }
  const source = context.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(context, "relay-pcm-capture", {
    numberOfInputs: 1,
    numberOfOutputs: 0,
    channelCount: 1,
  });
  let sequence = 0;
  const started = performance.now();
  node.port.onmessage = (event: MessageEvent<{ pcm: ArrayBuffer; rms: number }>) => {
    const pcm = new Int16Array(event.data.pcm);
    if (pcm.length !== FRAME_SAMPLES) return;
    level.current = Math.min(1, event.data.rms * 4);
    sequence += 1;
    onFrame(
      encodeFrame(
        { sequence, turnId: 0, timestampMs: Math.round(performance.now() - started), endOfStream: false },
        pcm,
      ),
    );
  };
  source.connect(node);

  return {
    async stop() {
      node.port.postMessage("stop");
      node.port.onmessage = null;
      source.disconnect();
      node.disconnect();
      for (const track of stream.getTracks()) track.stop();
      level.current = 0;
      await context.close();
    },
  };
}
