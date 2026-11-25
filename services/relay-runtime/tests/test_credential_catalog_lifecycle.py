"""WP-04.1 regression: key lifecycle -> catalog refresh, with the REAL sidecar process.

The UI used to fetch the catalog once at connect time, so a key saved afterwards left every
live model disabled (``KEY_MISSING``) until restart. The runtime now pushes ``catalog.snapshot``
whenever the host changes the credential. Fake keys only; nothing here talks to OpenAI.
"""

from __future__ import annotations

import json
import secrets
import subprocess
from pathlib import Path
from typing import Any

import pytest
from websockets.sync.client import connect

from tests.test_sidecar_process import _recv, _send, _spawn

pytestmark = pytest.mark.integration

FAKE_KEY = "sk-relaycatalogtest-" + "K" * 40  # fake; never a real credential
ORIGIN = "http://tauri.localhost"
LIVE_IDS = {"openai-realtime-gateway", "openai-gpt-live-gateway"}


def _bootstrap(tmp_path: Path, token: str, *, allow_live: bool = True) -> dict[str, Any]:
    return {
        "type": "bootstrap",
        "protocol": "relay-control/1",
        "ws_token": token,
        "data_dir": str(tmp_path / "data"),
        "allowed_origins": [ORIGIN],
        "allow_live": allow_live,
    }


def _set_key(proc: subprocess.Popen[bytes], request_id: int, secret: str) -> None:
    message = {"type": "credential.set", "id": request_id, "provider": "openai", "secret": secret}
    _send(proc, message)


def _auth(ws: Any, token: str) -> None:
    ws.send(
        json.dumps(
            {
                "schema_version": "1.0",
                "request_id": "a",
                "type": "auth",
                "payload": {"token": token},
            }
        )
    )
    assert json.loads(ws.recv())["type"] == "auth.ok"


def _next_snapshot(ws: Any, timeout: float = 5.0) -> dict[str, Any]:
    while True:
        message = json.loads(ws.recv(timeout=timeout))
        if message["type"] == "catalog.snapshot":
            return message["payload"]


def _state(snapshot: dict[str, Any]) -> dict[str, tuple[bool, str | None]]:
    return {
        p["provider_id"]: (p["selectable"], p["unavailable_reason"]) for p in snapshot["providers"]
    }


def _get_catalog(ws: Any) -> dict[str, Any]:
    ws.send(
        json.dumps(
            {"schema_version": "1.0", "request_id": "c", "type": "catalog.get", "payload": {}}
        )
    )
    return _next_snapshot(ws)


def _start(tmp_path: Path, **kwargs: Any) -> tuple[subprocess.Popen[bytes], str, int]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(32)
    proc = _spawn(tmp_path)
    _send(proc, _bootstrap(tmp_path, token, **kwargs))
    ready = _recv(proc)
    assert ready["type"] == "ready"
    return proc, token, int(ready["port"])


def _stop(proc: subprocess.Popen[bytes]) -> bytes:
    _send(proc, {"type": "shutdown", "id": 99})
    _recv(proc)
    assert proc.wait(timeout=15) == 0
    assert proc.stderr is not None
    return proc.stderr.read()


def test_key_missing_then_saved_changed_and_deleted_refresh_the_catalog(tmp_path: Path) -> None:
    proc, token, port = _start(tmp_path)
    try:
        with connect(f"ws://127.0.0.1:{port}/", origin=ORIGIN) as ws:  # type: ignore[arg-type]
            _auth(ws, token)
            before = _get_catalog(ws)
            assert before["api_key_configured"] is False
            assert all(_state(before)[i] == (False, "KEY_MISSING") for i in LIVE_IDS)
            assert _state(before)["fake-scripted"] == (
                True,
                None,
            )  # test provider never needs a key

            _send(
                proc, {"type": "credential.set", "id": 1, "provider": "openai", "secret": FAKE_KEY}
            )
            assert _recv(proc)["ok"] is True
            pushed = _next_snapshot(ws)  # no catalog.get needed: the runtime pushes it
            assert pushed["api_key_configured"] is True
            assert all(_state(pushed)[i] == (True, None) for i in LIVE_IDS)

            other = "sk-relaycatalogtest-" + "L" * 40
            _set_key(proc, 2, other)
            assert _recv(proc)["ok"] is True
            assert _next_snapshot(ws)["api_key_configured"] is True  # replaced, still configured

            _send(proc, {"type": "credential.clear", "id": 3})
            assert _recv(proc)["ok"] is True
            cleared = _next_snapshot(ws)
            assert cleared["api_key_configured"] is False
            assert all(_state(cleared)[i] == (False, "KEY_MISSING") for i in LIVE_IDS)
    finally:
        err = _stop(proc) if proc.poll() is None else b""
    assert FAKE_KEY.encode() not in err and b"relaycatalogtest" not in err


def test_live_disabled_is_reported_even_with_a_key(tmp_path: Path) -> None:
    proc, token, port = _start(tmp_path, allow_live=False)
    try:
        with connect(f"ws://127.0.0.1:{port}/", origin=ORIGIN) as ws:  # type: ignore[arg-type]
            _auth(ws, token)
            _send(
                proc, {"type": "credential.set", "id": 1, "provider": "openai", "secret": FAKE_KEY}
            )
            assert _recv(proc)["ok"] is True
            snapshot = _next_snapshot(ws)
            assert snapshot["api_key_configured"] is True
            assert all(_state(snapshot)[i] == (False, "LIVE_DISABLED") for i in LIVE_IDS)
    finally:
        _stop(proc)


def test_credential_change_without_a_connected_ui_is_safe_and_visible_on_next_connect(
    tmp_path: Path,
) -> None:
    proc, token, port = _start(tmp_path)
    try:
        _set_key(proc, 1, FAKE_KEY)
        assert _recv(proc)["ok"] is True  # no UI connected: the push is simply dropped
        with connect(f"ws://127.0.0.1:{port}/", origin=ORIGIN) as ws:  # type: ignore[arg-type]
            _auth(ws, token)
            assert _get_catalog(ws)["api_key_configured"] is True
    finally:
        _stop(proc)


def test_new_runtime_process_starts_locked_until_the_host_forwards_the_stored_key(
    tmp_path: Path,
) -> None:
    """Runtime restart: state lives in the host vault, not in the sidecar (it forwards on start)."""
    first, token, port = _start(tmp_path / "a")
    try:
        _set_key(first, 1, FAKE_KEY)
        assert _recv(first)["ok"] is True
    finally:
        _stop(first)
    second, token2, port2 = _start(tmp_path / "b")
    try:
        with connect(f"ws://127.0.0.1:{port2}/", origin=ORIGIN) as ws:  # type: ignore[arg-type]
            _auth(ws, token2)
            assert _get_catalog(ws)["api_key_configured"] is False  # sidecar keeps no key
            _send(
                second,
                {"type": "credential.set", "id": 1, "provider": "openai", "secret": FAKE_KEY},
            )
            assert _recv(second)["ok"] is True
            assert _next_snapshot(ws)["api_key_configured"] is True  # host forward => refreshed
    finally:
        _stop(second)
    assert token != token2 and port != 0
