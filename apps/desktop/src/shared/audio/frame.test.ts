import { describe, expect, it } from "vitest";
import { decodeFrame, encodeFrame, rmsLevel } from "./frame";

describe("relay-audio/1 codec", () => {
  it("round-trips header and samples", () => {
    const pcm = Int16Array.from({ length: 320 }, (_, i) => (i % 2 ? 1000 : -1000));
    const buffer = encodeFrame({ sequence: 7, turnId: 2, timestampMs: 140, endOfStream: false }, pcm);
    expect(buffer.byteLength).toBe(16 + 640);
    const decoded = decodeFrame(buffer);
    expect(decoded).toMatchObject({ sequence: 7, turnId: 2, timestampMs: 140, endOfStream: false });
    expect(Array.from(decoded.pcm)).toEqual(Array.from(pcm));
  });

  it("matches the Python wire layout byte for byte", () => {
    // Same bytes as relay_runtime WireAudioFrame(7, 2, 140, b"\x01\x00").encode()
    const buffer = encodeFrame({ sequence: 7, turnId: 2, timestampMs: 140, endOfStream: false }, Int16Array.of(1));
    expect(Array.from(new Uint8Array(buffer))).toEqual([
      0x52, 0x41, 1, 0, 7, 0, 0, 0, 2, 0, 0, 0, 140, 0, 0, 0, 1, 0,
    ]);
  });

  it("rejects malformed frames", () => {
    expect(() => decodeFrame(new ArrayBuffer(4))).toThrow();
    const bad = encodeFrame({ sequence: 0, turnId: 0, timestampMs: 0, endOfStream: false }, Int16Array.of(1));
    new Uint8Array(bad)[0] = 0x58;
    expect(() => decodeFrame(bad)).toThrow();
  });

  it("computes bounded rms", () => {
    expect(rmsLevel(new Int16Array(320))).toBe(0);
    expect(rmsLevel(Int16Array.from({ length: 320 }, () => 32767))).toBeCloseTo(1, 3);
  });
});
