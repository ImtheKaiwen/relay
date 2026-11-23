"""Binary audio frame wire format (UI <-> runtime), contract ``relay-audio/1``.

Layout (little-endian, 16-byte header, then PCM16LE mono payload)::

    0  2s  magic  b"RA"
    2  B   version (1)
    3  B   flags   (bit0: end-of-stream; other bits reserved = 0)
    4  I   sequence (per direction, monotonic)
    8  I   turn_id  (0 = unspecified; outbound uses the Gateway turn id)
    12 I   capture timestamp, monotonic milliseconds modulo 2**32

The sample rate is negotiated in ``session.state.capabilities.audio`` and is 16 kHz
for the Gateway desktop path in M0 (the Gateway adapter resamples for providers).
Semantic events never travel inside audio frames (03 §5).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Final

MAGIC: Final[bytes] = b"RA"
VERSION: Final[int] = 1
HEADER = struct.Struct("<2sBBIII")
HEADER_SIZE: Final[int] = HEADER.size
MAX_PAYLOAD: Final[int] = 64 * 1024 - HEADER_SIZE
FLAG_EOS: Final[int] = 0x01
SAMPLE_RATE_HZ: Final[int] = 16_000


class AudioFrameError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class WireAudioFrame:
    sequence: int
    turn_id: int
    timestamp_ms: int
    payload: bytes
    end_of_stream: bool = False

    def encode(self) -> bytes:
        flags = FLAG_EOS if self.end_of_stream else 0
        header = HEADER.pack(
            MAGIC,
            VERSION,
            flags,
            self.sequence & 0xFFFFFFFF,
            self.turn_id & 0xFFFFFFFF,
            self.timestamp_ms & 0xFFFFFFFF,
        )
        return header + self.payload


def decode_frame(data: bytes) -> WireAudioFrame:
    if len(data) < HEADER_SIZE:
        raise AudioFrameError("frame shorter than header")
    magic, version, flags, sequence, turn_id, timestamp = HEADER.unpack_from(data)
    if magic != MAGIC or version != VERSION:
        raise AudioFrameError("unsupported audio frame version")
    if flags & ~FLAG_EOS:
        raise AudioFrameError("reserved flag bits set")
    payload = bytes(data[HEADER_SIZE:])
    eos = bool(flags & FLAG_EOS)
    if not eos and (not payload or len(payload) % 2):
        raise AudioFrameError("PCM16 payload must be non-empty and even-sized")
    if len(payload) > MAX_PAYLOAD:
        raise AudioFrameError("payload too large")
    return WireAudioFrame(sequence, turn_id, timestamp, payload, eos)
