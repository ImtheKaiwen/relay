/**
 * Assistant audio playback with turn invalidation (barge-in, 02 §8).
 * Bounded: at most MAX_QUEUED_SECONDS of audio is scheduled ahead; older turns
 * are discarded the moment a newer turn id or a flush arrives.
 */
import { decodeFrame, rmsLevel, SAMPLE_RATE_HZ } from "./frame";
import type { LevelRef } from "./capture";

const MAX_QUEUED_SECONDS = 2;

export class AudioPlayback {
  private context: AudioContext | null = null;
  private nextStart = 0;
  private currentTurn = 0;
  private sources = new Set<AudioBufferSourceNode>();
  dropped = 0;

  constructor(private readonly level: LevelRef) {}

  private ensureContext(): AudioContext {
    this.context ??= new AudioContext({ sampleRate: SAMPLE_RATE_HZ, latencyHint: "interactive" });
    return this.context;
  }

  enqueue(buffer: ArrayBuffer): void {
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
    const startAt = Math.max(context.currentTime, this.nextStart);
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
    this.level.current = 0;
  }

  async close(): Promise<void> {
    this.flush();
    const context = this.context;
    this.context = null;
    if (context) await context.close();
  }
}
