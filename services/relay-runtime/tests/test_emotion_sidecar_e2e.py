"""WP-04.2: real SER model through the REAL sidecar process and its WebSocket (local only).

Chain under test (no microphone, no OpenAI, no cost): binary PCM frames over the authenticated WS ->
LiveSession (fake provider) -> single-stream fan-out -> emotion queue -> separate worker process ->
ONNX inference -> ``emotion.observation`` events back on the WS. The audio is the model folder's own
English/French sample recording, so this proves the plumbing and that labels are the model's real
classes; it says NOTHING about Turkish accuracy and is NOT a real-microphone test.

Runs against ``python -m relay_runtime`` and, when RELAY_RUNTIME_EXE is set, the frozen sidecar too
(the worker is then the same executable re-launched with --emotion-worker: no Python anywhere).
"""

from __future__ import annotations

import json
import os
import secrets
import struct
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any

import pytest
from websockets.sync.client import connect

from relay_runtime.contracts.audio_frame import WireAudioFrame
from relay_runtime.emotion.adapters.ser_v5 import LABELS

MODEL_DIR = os.environ.get("RELAY_EMOTION_MODEL_DIR")
EXE = os.environ.get("RELAY_RUNTIME_EXE")
ORIGIN = "http://tauri.localhost"
pytestmark = [
    pytest.mark.integration,
    pytest.mark.real_model,
    pytest.mark.skipif(
        not MODEL_DIR or not Path(MODEL_DIR).is_dir(), reason="local SER model folder not available"
    ),
]
FRAME = 320


def _spawn(tmp_path: Path, frozen: bool) -> subprocess.Popen[bytes]:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("OPENAI", "PYTHON", "RELAY_EMOTION", "VIRTUAL_ENV", "UV_"))
    }
    if frozen:  # an installed app must work with no Python reachable at all
        env["PATH"] = os.pathsep.join(
            part for part in env.get("PATH", "").split(os.pathsep) if "python" not in part.lower()
        )
    argv = [EXE] if frozen and EXE else [sys.executable, "-m", "relay_runtime"]
    return subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        cwd=tmp_path,
    )


def _line(proc: subprocess.Popen[bytes]) -> dict[str, Any]:
    assert proc.stdout is not None
    return json.loads(proc.stdout.readline())


def _wav_pcm(seconds: float) -> bytes:
    # The installed model has no sample audio (it is not shipped); use the developer copy's samples.
    base = Path(os.environ.get("RELAY_EMOTION_SAMPLE_DIR") or MODEL_DIR or "")
    path = base / "ser/demo/samples/en_calm_then_angry_car.wav"
    with wave.open(str(path)) as handle:
        return handle.readframes(int(handle.getframerate() * seconds))


def _pump(ws: Any, frames: bytes, start_seq: int, events: list[dict[str, Any]]) -> int:
    """Send 20 ms frames in real time and collect whatever events arrive meanwhile."""
    seq = start_seq
    began = time.perf_counter()
    count = len(frames) // (FRAME * 2)
    for i in range(count):
        seq += 1
        payload = frames[i * FRAME * 2 : (i + 1) * FRAME * 2]
        ws.send(WireAudioFrame(seq, 0, seq * 20, payload).encode())
        deadline = began + (i + 1) * 0.02
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                break
            try:
                message = ws.recv(timeout=remaining)
            except TimeoutError:
                break
            if isinstance(message, str):
                events.append(json.loads(message))
    return seq


@pytest.mark.parametrize("frozen", [False, True], ids=["dev-sidecar", "frozen-sidecar"])
def test_real_model_produces_observations_over_the_real_ws(tmp_path: Path, frozen: bool) -> None:
    if frozen and not (EXE and Path(EXE).is_file()):
        pytest.skip("RELAY_RUNTIME_EXE not set")
    tmp_path.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(32)
    proc = _spawn(tmp_path, frozen)
    bootstrap: dict[str, Any] = {
        "type": "bootstrap",
        "emotion_allowed": True,
        "protocol": "relay-control/1",
        "ws_token": token,
        "data_dir": str(tmp_path / "data"),
        "allowed_origins": [ORIGIN],
        "emotion_model_dir": MODEL_DIR,
    }
    events: list[dict[str, Any]] = []
    try:
        assert proc.stdin is not None
        proc.stdin.write((json.dumps(bootstrap) + "\n").encode())
        proc.stdin.flush()
        ready = _line(proc)
        assert ready["type"] == "ready"
        with connect(f"ws://127.0.0.1:{ready['port']}/", origin=ORIGIN) as ws:  # type: ignore[arg-type]
            hello = {"schema_version": "1.0", "request_id": "a", "type": "auth"}
            ws.send(json.dumps({**hello, "payload": {"token": token}}))
            assert json.loads(ws.recv())["type"] == "auth.ok"

            def request(rid: str, kind: str, payload: dict[str, Any]) -> None:
                ws.send(
                    json.dumps(
                        {
                            "schema_version": "1.0",
                            "request_id": rid,
                            "type": kind,
                            "payload": payload,
                        }
                    )
                )

            request(
                "m",
                "emotion.set_mode",
                {
                    "mode": "visual_only",
                    "consent_version": "emotion-consent-v2",
                    "local_analysis_consent": True,
                    "share_with_provider_consent": False,
                },
            )
            request(
                "s",
                "session.start",
                {"provider_id": "fake-scripted", "model_id": "fake-scripted-v1"},
            )
            states: list[str] = []
            deadline = time.time() + 60
            while time.time() < deadline:
                message = json.loads(ws.recv(timeout=60))
                events.append(message)
                states = [
                    e["payload"]["model_state"] for e in events if e["type"] == "emotion.status"
                ]
                if "ready" in states and any(e["type"] == "session.state" for e in events):
                    break
            assert "ready" in states, states  # model loaded (hash gate passed) in the sidecar

            seq = _pump(ws, _wav_pcm(14.0), 0, events)  # ~14 s of real speech audio
            silence_from = len(events)
            _pump(
                ws, struct.pack("<h", 0) * (FRAME * 450), seq, events
            )  # 9 s of digital silence (slow machines lag a few windows)
            observations = [e for e in events if e["type"] == "emotion.observation"]
            late = [e for e in events[silence_from:] if e["type"] == "emotion.observation"]
    finally:
        if proc.stdin is not None:
            proc.stdin.write(b'{"type":"shutdown","id":9}\n')
            proc.stdin.flush()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()

    lat = sorted(o["payload"]["latency_ms"] for o in observations)
    n_usable = len([o for o in observations if o["payload"]["label"]])
    p50, p95 = lat[len(lat) // 2], lat[int(0.95 * (len(lat) - 1))]
    print(
        f"\nOBS n={len(observations)} usable={n_usable} "
        f"latency_ms p50={p50:.0f} p95={p95:.0f} max={lat[-1]:.0f}"
    )
    assert observations, "no emotion.observation reached the UI side of the WebSocket"
    usable = [o["payload"] for o in observations if o["payload"]["label"]]
    assert usable, [o["payload"] for o in observations][:3]
    assert all(p["label"] in LABELS for p in usable)  # the model's own classes, never invented
    assert all(p["source"] == "local_emotion_model" for p in usable)  # not the test adapter
    assert all(p["confidence"] is None for p in usable)  # uncalibrated score is never exposed
    # Silence must not produce an invented emotion once the 3 s window holds only silence.
    tail = late[-2:]
    assert tail and all(o["payload"]["label"] is None for o in tail), [o["payload"] for o in late]
    # OpenAI never saw any emotion data: visual_only has no outbound path (fake provider here too).
    assert not [e for e in events if e["type"].startswith("provider.")]
