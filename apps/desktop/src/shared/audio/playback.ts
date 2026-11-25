/**
 * Assistant audio playback with turn invalidation (barge-in, 02 §8).
 * Bounded: at most MAX_QUEUED_SECONDS of audio is scheduled ahead; older turns
 * are discarded the moment a newer turn id or a flush arrives.
 */
import { decodeFrame, rmsLevel, SAMPLE_RATE_HZ } from "./frame";
import type { LevelRef } from "./capture";

const MAX_QUEUED_SECONDS = 2;
const UNDERRUN_MAX_GAP_S = 0.3;

type SinkContext = AudioContext & { setSinkId?: (id: string) => Promise<void> };

export interface PlaybackStats {
  played: number;
  dropped: number;
  /** Frames that arrived after the scheduled timeline had run dry (audible gap). */
  underruns: number;
  queuedSeconds: number;
  outputRouting: "selected" | "default";
}

export class AudioPlayback {
  private context: AudioContext | null = null;
  private sinkId: string | null = null;
  private routing: "selected" | "default" = "default";
  private played = 0;
  private underruns = 0;
  private closed = false;
  private streaming = false;
  private nextStart = 0;
  private currentTurn = 0;
  private sources = new Set<AudioBufferSourceNode>();
  dropped = 0;

  constructor(private readonly level: LevelRef) {}

  private ensureContext(): AudioContext {
    if (!this.context) {
      this.context = new AudioContext({ sampleRate: SAMPLE_RATE_HZ, latencyHint: "interactive" });
      void this.applySink(this.context);
    }
    return this.context;
  }

  /** True when the runtime can route output to a chosen device (WebView2/Chromium `setSinkId`). */
  static supportsSinkSelection(): boolean {
    return typeof AudioContext !== "undefined" && "setSinkId" in AudioContext.prototype;
  }

  private async applySink(context: SinkContext): Promise<void> {
    if (!this.sinkId || typeof context.setSinkId !== "function") {
      this.routing = "default";
      return;
    }
    try {
      await context.setSinkId(this.sinkId);
      this.routing = "selected";
    } catch {
      this.routing = "default"; // device gone or refused: stay on the Windows default output
    }
  }

  /** Choose the output device (null = system default). Safe to call at any time. */
  async setOutputDevice(deviceId: string | null): Promise<"selected" | "default"> {
    this.sinkId = deviceId;
    if (this.context) await this.applySink(this.context);
    else this.routing = "default";
    return this.routing;
  }

  stats(): PlaybackStats {
    const context = this.context;
    return {
      played: this.played,
      dropped: this.dropped,
      underruns: this.underruns,
      queuedSeconds: context ? Math.max(0, this.nextStart - context.currentTime) : 0,
      outputRouting: this.routing,
    };
  }

  enqueue(buffer: ArrayBuffer): void {
    if (this.closed) {
      this.dropped += 1; // late frame after the session/player was closed
      return;
    }
    let frame;
    try {
      frame = decodeFrame(buffer);
    } catch {
      this.dropped += 1;
      return;
    }
    if (frame.turnId < this.currentTurn) {
      this.dropped += 1; // stale turn after barge-in
      return;
    }
    if (frame.turnId > this.currentTurn) {
      this.flush();
      this.currentTurn = frame.turnId;
    }
    const context = this.ensureContext();
    if (this.nextStart - context.currentTime > MAX_QUEUED_SECONDS) {
      this.dropped += 1;
      return;
    }
    const audio = context.createBuffer(1, frame.pcm.length, SAMPLE_RATE_HZ);
    const channel = audio.getChannelData(0);
    for (let i = 0; i < frame.pcm.length; i += 1) channel[i] = (frame.pcm[i] ?? 0) / 32768;
    const source = context.createBufferSource();
    source.buffer = audio;
    source.connect(context.destination);
    // A short gap (< 300 ms) mid-utterance is an underrun; a longer one is simply a new utterance.
    const gap = context.currentTime - this.nextStart;
    if (this.streaming && gap > 0 && gap < UNDERRUN_MAX_GAP_S) this.underruns += 1;
    this.streaming = true;
    const startAt = Math.max(context.currentTime, this.nextStart);
    this.played += 1;
    source.start(startAt);
    this.nextStart = startAt + audio.duration;
    this.sources.add(source);
    const level = rmsLevel(frame.pcm);
    source.onended = () => {
      this.sources.delete(source);
      if (this.sources.size === 0) this.level.current = 0;
    };
    this.level.current = Math.min(1, level * 4);
  }

  /** Barge-in / stop: stop everything scheduled and forget the timeline. */
  flush(): void {
    for (const source of this.sources) {
      try {
        source.stop();
      } catch {
        /* already stopped */
      }
    }
    this.sources.clear();
    this.nextStart = 0;
    this.streaming = false;
    this.level.current = 0;
  }

  async close(): Promise<void> {
    this.closed = true;
    this.flush();
    const context = this.context;
    this.context = null;
    if (context) await context.close();
  }
}
