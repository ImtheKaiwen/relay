"""Synthetic stand-in for the SER worker (same wire protocol). Used by CI; contains no model."""

import json
import struct
import sys
import time

HEADER = struct.Struct("<4sIII")
mode = sys.argv[1] if len(sys.argv) > 1 else "ok"


def reply(obj: dict[str, object]) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


reply(
    {
        "type": "ready",
        "labels": ["angry", "disgust", "fear", "happy", "neutral", "sad", "surprise"],
        "load_ms": 1.0,
    }
)
count = 0
stdin = sys.stdin.buffer
while True:
    head = stdin.read(HEADER.size)
    if len(head) < HEADER.size:
        sys.exit(0)
    _, rid, n, flags = HEADER.unpack(head)
    payload = stdin.read(n * 2)
    count += 1
    if mode == "crash_on_2" and count == 2:
        sys.exit(9)
    if mode == "slow_on_2" and count == 2:
        time.sleep(1.5)
    if mode == "hang_forever":
        time.sleep(3600)
    if mode == "garbage" and count == 2:
        sys.stdout.write("not json\n")
        sys.stdout.flush()
        continue
    energy = sum(abs(b) for b in payload[::2]) / max(len(payload) // 2, 1)
    if energy < 1:
        reply(
            {"id": rid, "ok": True, "label": None, "score": None, "quality": "silence", "ms": 0.1}
        )
    else:
        reply(
            {
                "id": rid,
                "ok": True,
                "label": "neutral",
                "score": 0.8,
                "quality": "usable",
                "ms": 0.1,
                "flags": flags,
            }
        )
