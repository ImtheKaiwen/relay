"""Smoke test for the *packaged* sidecar (PyInstaller onedir), opt-in via RELAY_RUNTIME_EXE.

Real component: ``dist/relay-runtime/relay-runtime.exe`` spawned with a sanitized
environment (no PYTHON* variables, Python directories removed from PATH), so it
must run without any global Python. The test harness itself uses Python only to
drive the stdio protocol. Measures cold start (spawn -> ready) over several runs.
"""

from __future__ import annotations

import json
import os
import secrets
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.client import connect

pytestmark = [pytest.mark.integration, pytest.mark.packaged]

EXE = os.environ.get("RELAY_RUNTIME_EXE")
CANARY = "sk-relaypackaged-" + "Z" * 40
ORIGIN = "http://tauri.localhost"


def _clean_env() -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("PYTHON", "VIRTUAL_ENV", "OPENAI", "UV_", "CONDA"))
    }
    path = env.get("PATH", "")
    env["PATH"] = os.pathsep.join(
        p for p in path.split(os.pathsep) if "python" not in p.lower() and ".venv" not in p.lower()
    )
    return env


def _spawn(tmp_path: Path) -> subprocess.Popen[bytes]:
    assert EXE is not None
    return subprocess.Popen(
        [EXE],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_clean_env(),
        cwd=tmp_path,
    )


def _send(proc: subprocess.Popen[bytes], message: dict[str, Any]) -> None:
    assert proc.stdin is not None
    proc.stdin.write((json.dumps(message) + "\n").encode())
    proc.stdin.flush()


def _recv(proc: subprocess.Popen[bytes]) -> dict[str, Any]:
    assert proc.stdout is not None
    line = proc.stdout.readline()
    assert line, "packaged sidecar closed stdout unexpectedly"
    return json.loads(line)


def _bootstrap(tmp_path: Path, token: str) -> dict[str, Any]:
    return {
        "type": "bootstrap",
        "emotion_allowed": True,
        "protocol": "relay-control/1",
        "ws_token": token,
        "data_dir": str(tmp_path / "data"),
        "allowed_origins": [ORIGIN],
    }


skip_unless_exe = pytest.mark.skipif(
    not EXE or not Path(EXE).is_file(), reason="set RELAY_RUNTIME_EXE to the packaged sidecar"
)


@skip_unless_exe
async def test_packaged_sidecar_runs_without_global_python(tmp_path: Path) -> None:
    token = secrets.token_hex(32)
    proc = _spawn(tmp_path)
    try:
        _send(proc, _bootstrap(tmp_path, token))
        ready = _recv(proc)
        assert ready["type"] == "ready" and ready["protocol"] == "relay-control/1"
        port = ready["port"]

        # Authenticated loopback WS works in the frozen build (websockets, pydantic, Gateway).
        async with connect(f"ws://127.0.0.1:{port}/", origin=ORIGIN) as ws:  # type: ignore[arg-type]
            await ws.send(
                json.dumps(
                    {
                        "schema_version": "1.0",
                        "request_id": "r1",
                        "type": "auth",
                        "payload": {"token": token},
                    }
                )
            )
            auth = json.loads(await ws.recv())
            assert auth["type"] == "auth.ok"
            await ws.send(
                json.dumps(
                    {
                        "schema_version": "1.0",
                        "request_id": "r2",
                        "type": "catalog.get",
                        "payload": {},
                    }
                )
            )
            catalog: dict[str, Any] = {}
            for _ in range(10):
                catalog = json.loads(await ws.recv())
                if catalog["type"] == "catalog.snapshot":
                    break
            assert catalog["type"] == "catalog.snapshot"
            ids = {p["provider_id"] for p in catalog["payload"]["providers"]}
            assert "openai-realtime-gateway" in ids  # optional transport is bundled

        _send(proc, {"type": "credential.set", "id": 1, "provider": "openai", "secret": CANARY})
        assert _recv(proc)["ok"] is True
        _send(proc, {"type": "shutdown", "id": 2})
        assert _recv(proc)["ok"] is True
        assert proc.wait(timeout=15) == 0  # clean exit with stdin still open
        assert proc.stderr is not None
        err = proc.stderr.read()
    finally:
        if proc.poll() is None:
            proc.kill()
    assert CANARY.encode() not in err and token.encode() not in err
    assert b"did not stop" not in err


@skip_unless_exe
def test_packaged_sidecar_cold_start_samples(tmp_path: Path) -> None:
    samples: list[float] = []
    for index in range(5):
        run_dir = tmp_path / f"run{index}"
        run_dir.mkdir()
        started = time.perf_counter()
        proc = _spawn(run_dir)
        try:
            _send(proc, _bootstrap(run_dir, secrets.token_hex(32)))
            assert _recv(proc)["type"] == "ready"
            samples.append((time.perf_counter() - started) * 1000)
            assert proc.stdin is not None
            proc.stdin.close()  # host gone -> sidecar exits
            assert proc.wait(timeout=15) == 0
        finally:
            if proc.poll() is None:
                proc.kill()
    print(
        "packaged sidecar spawn->ready ms (n=5, this machine; not a benchmark): "
        f"min={min(samples):.0f} median={statistics.median(samples):.0f} max={max(samples):.0f}"
    )


@skip_unless_exe
async def test_packaged_sidecar_reports_emotion_unavailable_not_a_crash(tmp_path: Path) -> None:
    """Regression: the hash list must be bundled; a missing model folder is a clean state."""
    token = secrets.token_hex(32)
    proc = _spawn(tmp_path)
    try:
        bootstrap = _bootstrap(tmp_path, token) | {"emotion_model_dir": str(tmp_path / "no-model")}
        _send(proc, bootstrap)
        ready = _recv(proc)
        assert ready["type"] == "ready"
        async with connect(f"ws://127.0.0.1:{ready['port']}/", origin=ORIGIN) as ws:  # type: ignore[arg-type]
            await ws.send(
                json.dumps(
                    {
                        "schema_version": "1.0",
                        "request_id": "a",
                        "type": "auth",
                        "payload": {"token": token},
                    }
                )
            )
            assert json.loads(await ws.recv())["type"] == "auth.ok"
            await ws.send(
                json.dumps(
                    {
                        "schema_version": "1.0",
                        "request_id": "m",
                        "type": "emotion.set_mode",
                        "payload": {
                            "mode": "visual_only",
                            "consent_version": "emotion-consent-v2",
                            "local_analysis_consent": True,
                            "share_with_provider_consent": False,
                        },
                    }
                )
            )
            states: list[tuple[str, str | None]] = []
            for _ in range(40):
                message = json.loads(await ws.recv())
                if message["type"] == "emotion.status":
                    payload = message["payload"]
                    states.append((payload["model_state"], payload["reason"]))
                    if payload["model_state"] in {"unavailable", "error", "ready"}:
                        break
            assert states[-1] == ("unavailable", "MODEL_DIR_MISSING"), states
        _send(proc, {"type": "shutdown", "id": 2})
        assert _recv(proc)["ok"] is True
        assert proc.wait(timeout=15) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
