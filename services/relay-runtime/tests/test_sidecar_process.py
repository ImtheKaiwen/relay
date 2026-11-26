"""Spawns the real sidecar process over the relay-control/1 stdio protocol (T-002, T-011)."""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.integration

CANARY_KEY = "sk-relaycanary-" + "Q" * 40  # fake value; never a real credential


def _spawn(tmp_path: Path) -> subprocess.Popen[bytes]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("OPENAI")}
    env["RELAY_LOG_LEVEL"] = "DEBUG"
    return subprocess.Popen(
        [sys.executable, "-m", "relay_runtime"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        cwd=tmp_path,
    )


def _send(proc: subprocess.Popen[bytes], message: dict[str, Any]) -> None:
    assert proc.stdin is not None
    proc.stdin.write((json.dumps(message) + "\n").encode())
    proc.stdin.flush()


def _recv(proc: subprocess.Popen[bytes]) -> dict[str, Any]:
    assert proc.stdout is not None
    line = proc.stdout.readline()
    assert line, "sidecar closed stdout unexpectedly"
    return json.loads(line)


def _bootstrap(tmp_path: Path, token: str) -> dict[str, Any]:
    return {
        "type": "bootstrap",
        "protocol": "relay-control/1",
        "ws_token": token,
        "data_dir": str(tmp_path / "data"),
        "allowed_origins": ["http://tauri.localhost"],
    }


def test_sidecar_bootstrap_health_credential_shutdown(tmp_path: Path) -> None:
    token = secrets.token_hex(32)
    started = time.perf_counter()
    proc = _spawn(tmp_path)
    try:
        _send(proc, _bootstrap(tmp_path, token))
        ready = _recv(proc)
        readiness_ms = (time.perf_counter() - started) * 1000
        assert ready["type"] == "ready" and ready["protocol"] == "relay-control/1"
        assert 1024 < ready["port"] < 65536
        print(f"sidecar readiness (dev interpreter, this machine): {readiness_ms:.0f} ms")

        _send(proc, {"type": "health", "id": 1})
        health = _recv(proc)
        assert health["type"] == "health.result" and health["health"]["status"] == "healthy"
        assert health["health"]["api_key_configured"] is False

        _send(proc, {"type": "credential.set", "id": 2, "provider": "openai", "secret": CANARY_KEY})
        assert _recv(proc) == {"type": "ack", "id": 2, "ok": True, "error": None}
        _send(proc, {"type": "health", "id": 3})
        assert _recv(proc)["health"]["api_key_configured"] is True

        _send(proc, {"type": "shutdown", "id": 4})
        assert _recv(proc)["ok"] is True
        out, err = proc.communicate(timeout=10)
        assert proc.returncode == 0
    finally:
        if proc.poll() is None:
            proc.kill()
    # Secret canary: neither the API key nor the WS token may appear on any stream.
    combined = out + err
    assert CANARY_KEY.encode() not in combined
    assert token.encode() not in combined
    # The only log file is the content-free diagnostics trace (WP-04.4).
    logs = [p.name for p in (tmp_path / "data").iterdir() if p.suffix in {".log", ".txt"}]
    assert logs == ["diagnostics.log"]
    trace = (tmp_path / "data" / "diagnostics.log").read_bytes()
    assert CANARY_KEY.encode() not in trace and token.encode() not in trace
    db = (tmp_path / "data" / "relay.db").read_bytes()
    assert CANARY_KEY.encode() not in db and token.encode() not in db


def test_shutdown_with_open_stdin_exits_cleanly_without_fallback(tmp_path: Path) -> None:
    """The host keeps the pipe open: the blocked reader must be cancelled, not abandoned."""
    proc = _spawn(tmp_path)
    try:
        _send(proc, _bootstrap(tmp_path, secrets.token_hex(32)))
        assert _recv(proc)["type"] == "ready"
        _send(proc, {"type": "shutdown", "id": 1})
        assert _recv(proc)["ok"] is True
        assert proc.wait(timeout=10) == 0  # stdin still open here; 0xC0000005 would fail
        assert proc.stderr is not None
        err = proc.stderr.read()
        assert b"did not stop" not in err
        assert b"Traceback" not in err
    finally:
        if proc.poll() is None:
            proc.kill()


def test_stdin_eof_shuts_runtime_down(tmp_path: Path) -> None:
    proc = _spawn(tmp_path)
    try:
        _send(proc, _bootstrap(tmp_path, secrets.token_hex(32)))
        assert _recv(proc)["type"] == "ready"
        assert proc.stdin is not None
        proc.stdin.close()  # host died
        assert proc.wait(timeout=10) == 0
    finally:
        if proc.poll() is None:
            proc.kill()


@pytest.mark.security
def test_invalid_bootstrap_exits_without_listening(tmp_path: Path) -> None:
    proc = _spawn(tmp_path)
    try:
        bad = _bootstrap(tmp_path, "short-token")
        _send(proc, bad)
        assert _recv(proc) == {"type": "fatal", "code": "BOOTSTRAP_INVALID"}
        assert proc.wait(timeout=10) == 2
    finally:
        if proc.poll() is None:
            proc.kill()
