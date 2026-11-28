"""Drive the web emotion service with N concurrent sessions and report latency.

    uv run python ../../scripts/web/emotion_load.py --url wss://localhost:8443/emotion/ws \
        --sessions 4 --seconds 20 [--wav speech.wav] [--insecure]

The token is read from RELAY_WEB_EMOTION_TOKEN. Without --wav a synthetic tone is sent: that
exercises capacity, not recognition. --insecure skips certificate checks and is accepted only
for localhost (Caddy's local certificate authority). Audio is not stored; only counts and
timings are printed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import ssl
import struct
import time
import wave
from urllib.parse import urlparse

from websockets.asyncio.client import connect

CHUNK = 3200  # samples, 200 ms


def audio(path: str | None, seconds: int) -> bytes:
    if path is None:
        return struct.pack(
            f"<{16000 * seconds}h",
            *(int(6000 * math.sin(i * 0.09) * (1 + math.sin(i * 0.0007)) / 2) for i in range(16000 * seconds)),
        )
    with wave.open(path, "rb") as handle:
        if (handle.getframerate(), handle.getnchannels(), handle.getsampwidth()) != (16000, 1, 2):
            raise SystemExit("the WAV must be 16 kHz mono PCM16")
        data = handle.readframes(handle.getnframes())
    return (data * (16000 * 2 * seconds // max(len(data), 1) + 1))[: 16000 * 2 * seconds]


async def session(args: argparse.Namespace, pcm: bytes, context: ssl.SSLContext | None) -> dict:
    token = os.environ["RELAY_WEB_EMOTION_TOKEN"]
    kwargs = {"ssl": context} if args.url.startswith("wss://") else {}
    async with connect(args.url, **kwargs) as ws:
        await ws.send(
            json.dumps(
                {
                    "type": "start",
                    "token": token,
                    "consent_version": "emotion-consent-v2",
                    "local_analysis_consent": True,
                }
            )
        )
        ready = json.loads(await ws.recv())
        latencies: list[float] = []
        validity: dict[str, int] = {}
        foreign = 0
        started = time.monotonic()

        async def read() -> None:
            nonlocal foreign
            async for message in ws:
                result = json.loads(message)
                latencies.append(result["latency_ms"])
                validity[result["validity"]] = validity.get(result["validity"], 0) + 1
                foreign += result["session_id"] != ready["session_id"]

        reader = asyncio.create_task(read())
        for index in range(0, len(pcm) // 2 // CHUNK):
            await asyncio.sleep(max(0.0, started + index * 0.2 - time.monotonic()))
            await ws.send(pcm[index * CHUNK * 2 : (index + 1) * CHUNK * 2])
        await asyncio.sleep(2.0)
        reader.cancel()
        return {"latencies": latencies, "validity": validity, "foreign": foreign}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--sessions", type=int, default=1)
    parser.add_argument("--seconds", type=int, default=20)
    parser.add_argument("--wav")
    parser.add_argument("--insecure", action="store_true")
    args = parser.parse_args()
    context = None
    if args.url.startswith("wss://"):
        context = ssl.create_default_context()
        if args.insecure:
            if urlparse(args.url).hostname not in {"localhost", "127.0.0.1", "::1"}:
                raise SystemExit("--insecure is for localhost only")
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
    pcm = audio(args.wav, args.seconds)
    results = await asyncio.gather(
        *(session(args, pcm, context) for _ in range(args.sessions)), return_exceptions=True
    )
    done = [r for r in results if isinstance(r, dict)]
    latencies = sorted(x for r in done for x in r["latencies"])
    expected = args.seconds - 2  # one result a second once the 3 s window is full
    print(
        json.dumps(
            {
                "sessions": args.sessions,
                "sessions_failed": len(results) - len(done),
                "results": len(latencies),
                "results_expected_about": expected * len(done),
                "latency_ms_p50": round(latencies[len(latencies) // 2]) if latencies else None,
                "latency_ms_p95": round(latencies[int(len(latencies) * 0.95)]) if latencies else None,
                "validity": {
                    k: sum(r["validity"].get(k, 0) for r in done) for k in {k for r in done for k in r["validity"]}
                },
                "results_from_another_session": sum(r["foreign"] for r in done),
            }
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
