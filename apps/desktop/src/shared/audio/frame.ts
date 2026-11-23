/** relay-audio/1 binary frame codec (mirrors relay_runtime.contracts.audio_frame). */

export const HEADER_SIZE = 16;
export const SAMPLE_RATE_HZ = 16_000;
export const FRAME_SAMPLES = 320; // 20 ms
const MAGIC_R = 0x52; // 'R'
const MAGIC_A = 0x41; // 'A'
const VERSION = 1;
const FLAG_EOS = 0x01;
const MAX_PAYLOAD = 64 * 1024 - HEADER_SIZE;

export interface AudioFrameHeader {
  sequence: number;
  turnId: number;
  timestampMs: number;
  endOfStream: boolean;
}

export function encodeFrame(header: AudioFrameHeader, pcm: Int16Array): ArrayBuffer {
  const payloadBytes = pcm.byteLength;
  if (payloadBytes > MAX_PAYLOAD) throw new RangeError("payload too large");
  const buffer = new ArrayBuffer(HEADER_SIZE + payloadBytes);
  const view = new DataView(buffer);
  view.setUint8(0, MAGIC_R);
  view.setUint8(1, MAGIC_A);
  view.setUint8(2, VERSION);
  view.setUint8(3, header.endOfStream ? FLAG_EOS : 0);
  view.setUint32(4, header.sequence >>> 0, true);
  view.setUint32(8, header.turnId >>> 0, true);
  view.setUint32(12, header.timestampMs >>> 0, true);
  const out = new Int16Array(buffer, HEADER_SIZE, pcm.length);
  out.set(pcm);
  return buffer;
}

export interface DecodedFrame extends AudioFrameHeader {
  pcm: Int16Array;
}

export function decodeFrame(buffer: ArrayBuffer): DecodedFrame {
  if (buffer.byteLength < HEADER_SIZE) throw new RangeError("frame shorter than header");
  const view = new DataView(buffer);
  if (view.getUint8(0) !== MAGIC_R || view.getUint8(1) !== MAGIC_A || view.getUint8(2) !== VERSION) {
    throw new RangeError("unsupported audio frame");
  }
  const flags = view.getUint8(3);
  if (flags & ~FLAG_EOS) throw new RangeError("reserved flag bits set");
  const payloadBytes = buffer.byteLength - HEADER_SIZE;
  if (payloadBytes % 2 !== 0) throw new RangeError("PCM16 payload must be even-sized");
  // Copy out so the decoded samples never alias a reused network buffer.
  const pcm = new Int16Array(buffer.slice(HEADER_SIZE));
  return {
    sequence: view.getUint32(4, true),
    turnId: view.getUint32(8, true),
    timestampMs: view.getUint32(12, true),
    endOfStream: (flags & FLAG_EOS) !== 0,
    pcm,
  };
}

/** Normalised RMS (0..1) of a PCM16 frame, for coarse UI levels only. */
export function rmsLevel(pcm: Int16Array): number {
  if (pcm.length === 0) return 0;
  let sum = 0;
  for (const sample of pcm) sum += sample * sample;
  return Math.min(1, Math.sqrt(sum / pcm.length) / 32768);
}
