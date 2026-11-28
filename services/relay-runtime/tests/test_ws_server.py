"""Loopback WebSocket security + full command flow (T-003, T-004)."""

from __future__ import annotations

import asyncio
import json
import secrets
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from relay_runtime.composition.root import RuntimeApp, RuntimeOptions
from relay_runtime.ipc.ws_server import CLOSE_AUTH_FAILED, LOOPBACK_HOST, RuntimeWsServer

pytestmark = pytest.mark.integration
ORIGIN = "http://tauri.localhost"


class Client:
    def __init__(self, ws: ClientConnection) -> None:
        self.ws = ws
        self.counter = 0
        self.events: list[dict[str, Any]] = []

    async def send(self, kind: str, payload: dict[str, Any] | None = None) -> str:
        self.counter += 1
        rid = f"req-{self.counter}"
        await self.ws.send(
            json.dumps(
                {"schema_version": "1.0", "request_id": rid, "type": kind, "payload": payload or {}}
            )
        )
        return rid

    async def next_event(self, kind: str, timeout: float = 2.0, **match: Any) -> dict[str, Any]:
        for event in self.events:
            if event["type"] == kind and all(
                event["payload"].get(k) == v for k, v in match.items()
            ):
                self.events.remove(event)
                return event
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise AssertionError(f"no {kind} event; saw {[e['type'] for e in self.events]}")
            raw = await asyncio.wait_for(self.ws.recv(), remaining)
            if isinstance(raw, bytes):
                continue
            event = json.loads(raw)
            if event["type"] == kind and all(
                event["payload"].get(k) == v for k, v in match.items()
            ):
                return event
            self.events.append(event)

    async def result(self, rid: str) -> dict[str, Any]:
        return (await self.next_event("command.result", request_id=rid))["payload"]


@pytest.fixture
async def runtime(tmp_path: Path) -> AsyncIterator[tuple[RuntimeWsServer, str, RuntimeApp]]:
    token = secrets.token_hex(32)
    app = RuntimeApp(RuntimeOptions(data_dir=tmp_path))
    server = RuntimeWsServer(token=token, handler=app, allowed_origins=frozenset({ORIGIN}))
    await server.start()
    yield server, token, app
    await app.shutdown()
    await server.close()


async def _authed(server: RuntimeWsServer, token: str) -> Client:
    ws = await connect(f"ws://127.0.0.1:{server.port}/", origin=ORIGIN)  # type: ignore[arg-type]
    client = Client(ws)
    await client.send("auth", {"token": token})
    await client.next_event("auth.ok")
    return client


def test_server_binds_loopback_only() -> None:
    assert LOOPBACK_HOST == "127.0.0.1"


@pytest.mark.security
async def test_foreign_origin_is_rejected(runtime: tuple[RuntimeWsServer, str, RuntimeApp]) -> None:
    server, _, _ = runtime
    with pytest.raises(InvalidStatus):
        await connect(f"ws://127.0.0.1:{server.port}/", origin="http://evil.example")  # type: ignore[arg-type]
    with pytest.raises(InvalidStatus):
        await connect(f"ws://127.0.0.1:{server.port}/")  # no Origin header at all
    assert server.origin_rejections == 2


@pytest.mark.security
async def test_token_in_query_is_rejected(runtime: tuple[RuntimeWsServer, str, RuntimeApp]) -> None:
    server, token, _ = runtime
    with pytest.raises(InvalidStatus):
        await connect(f"ws://127.0.0.1:{server.port}/?token={token}", origin=ORIGIN)  # type: ignore[arg-type]


@pytest.mark.security
@pytest.mark.parametrize("first", ["wrong-token", "not-json", "session.start"])
async def test_unauthenticated_frames_are_rejected(
    runtime: tuple[RuntimeWsServer, str, RuntimeApp], first: str
) -> None:
    server, _, app = runtime
    async with connect(f"ws://127.0.0.1:{server.port}/", origin=ORIGIN) as ws:  # type: ignore[arg-type]
        if first == "wrong-token":
            message = {
                "schema_version": "1.0",
                "request_id": "r",
                "type": "auth",
                "payload": {"token": "0" * 64},
            }
            await ws.send(json.dumps(message))
        elif first == "not-json":
            await ws.send("{oops")
        else:
            message = {
                "schema_version": "1.0",
                "request_id": "r",
                "type": "session.start",
                "payload": {"provider_id": "fake-scripted", "model_id": "fake-scripted-v1"},
            }
            await ws.send(json.dumps(message))
        with pytest.raises(ConnectionClosed) as closed:
            await ws.recv()
        assert closed.value.rcvd is not None and closed.value.rcvd.code == CLOSE_AUTH_FAILED
    assert app.session is None


@pytest.mark.security
async def test_binary_audio_before_auth_is_rejected(
    runtime: tuple[RuntimeWsServer, str, RuntimeApp],
) -> None:
    server, _, app = runtime
    async with connect(f"ws://127.0.0.1:{server.port}/", origin=ORIGIN) as ws:  # type: ignore[arg-type]
        await ws.send(b"RA\x01\x00" + b"\x00" * 12 + b"\x00\x01")
        with pytest.raises(ConnectionClosed):
            await ws.recv()
    assert server.auth_failures == 1 and app.connection is None


@pytest.mark.security
async def test_schema_violations_fail_closed(
    runtime: tuple[RuntimeWsServer, str, RuntimeApp],
) -> None:
    server, token, _ = runtime
    client = await _authed(server, token)
    await client.ws.send(
        json.dumps(
            {"schema_version": "9.0", "request_id": "v", "type": "tasks.list", "payload": {}}
        )
    )
    assert (await client.result("v"))["error_code"] == "SCHEMA_VERSION_UNSUPPORTED"
    await client.ws.send(
        json.dumps(
            {"schema_version": "1.0", "request_id": "u", "type": "system.exec", "payload": {}}
        )
    )
    assert (await client.result("u"))["error_code"] == "SCHEMA_INVALID"
    await client.ws.send(
        json.dumps(
            {
                "schema_version": "1.0",
                "request_id": "x",
                "type": "tasks.list",
                "payload": {"extra": 1},
            }
        )
    )
    assert (await client.result("x"))["error_code"] == "SCHEMA_INVALID"
    await client.ws.close()


@pytest.mark.security
async def test_oversized_frame_closes_connection(
    runtime: tuple[RuntimeWsServer, str, RuntimeApp],
) -> None:
    server, token, _ = runtime
    client = await _authed(server, token)
    await client.ws.send("x" * (70 * 1024))
    with pytest.raises(ConnectionClosed):
        for _ in range(10):
            await asyncio.wait_for(client.ws.recv(), 2)


async def test_full_fake_provider_flow_over_websocket(
    runtime: tuple[RuntimeWsServer, str, RuntimeApp],
) -> None:
    server, token, app = runtime
    client = await _authed(server, token)
    catalog_rid = await client.send("catalog.get")
    snapshot = (await client.next_event("catalog.snapshot"))["payload"]
    await client.result(catalog_rid)
    live = [p for p in snapshot["providers"] if p["provider_id"] != "fake-scripted"]
    assert all(p["selectable"] is False for p in live), "live disabled by default options"
    assert all(p["unavailable_reason"] == "LIVE_DISABLED" for p in live)
    caps = {p["provider_id"]: p["capabilities"]["tool_calling"] for p in live}
    assert caps == {"openai-realtime-gateway": True, "openai-gpt-live-gateway": True}
    assert all(p["live_limits"]["remaining_live_sessions"] == 3 for p in live)
    assert all(p["pricing"] and p["pricing"][0]["source_url"].startswith("https://") for p in live)

    rid = await client.send(
        "session.start", {"provider_id": "fake-scripted", "model_id": "fake-scripted-v1"}
    )
    started = await client.result(rid)
    assert started["ok"] is True
    session_id = started["data"]["session_id"]

    rid = await client.send("session.input_text", {"text": "görev ekle: WS üzerinden görev"})
    await client.result(rid)
    requested = await client.next_event("approval.requested")
    assert requested["session_id"] == session_id
    approval = requested["payload"]

    # Tampered decision (params hash of something else) is refused...
    rid = await client.send(
        "approval.respond",
        {"approval_id": approval["approval_id"], "decision": "approve", "params_hash": "f" * 64},
    )
    assert (await client.result(rid))["error_code"] == "APPROVAL_BINDING_MISMATCH"
    # ...the honest one succeeds exactly once.
    respond = {
        "approval_id": approval["approval_id"],
        "decision": "approve",
        "params_hash": approval["params_hash"],
    }
    rid = await client.send("approval.respond", respond)
    assert (await client.result(rid))["ok"] is True
    rid = await client.send("approval.respond", respond)
    assert (await client.result(rid))["error_code"] == "APPROVAL_NOT_PENDING"

    completed = await client.next_event("tool.completed")
    assert completed["payload"]["outcome"] == "succeeded"
    spoken = await client.next_event("transcript.final", speaker="assistant")
    assert spoken["payload"]["text"] == "Görev eklendi: WS üzerinden görev"

    rid = await client.send("tasks.list")
    tasks = (await client.next_event("tasks.snapshot"))["payload"]["tasks"]
    assert [t["title"] for t in tasks] == ["WS üzerinden görev"]

    rid = await client.send("session.stop")
    assert (await client.result(rid))["ok"] is True
    assert app.session is None
    await client.ws.close()


async def test_emotion_modes_over_websocket(
    runtime: tuple[RuntimeWsServer, str, RuntimeApp],
) -> None:
    server, token, _ = runtime
    client = await _authed(server, token)
    status = await client.next_event("emotion.status")
    assert status["payload"]["mode"] == "off"
    rid = await client.send(
        "emotion.set_mode",
        {
            "mode": "adaptive",
            "consent_version": "emotion-consent-v2",
            "local_analysis_consent": True,
            "share_with_provider_consent": False,
        },
    )
    result = await client.result(rid)
    assert result["error_code"] == "EMOTION_CONSENT_REQUIRED"
    assert result["data"]["mode"] == "off"
    rid = await client.send(
        "emotion.set_mode",
        {
            "mode": "visual_only",
            "consent_version": "emotion-consent-v2",
            "local_analysis_consent": True,
            "share_with_provider_consent": False,
        },
    )
    result = await client.result(rid)
    assert result["ok"] is True  # consent accepted...
    status = await client.next_event("emotion.status", model_state="unavailable")
    assert status["payload"]["reason"] == "MODEL_NOT_PROVIDED"  # ...but no model exists
    await client.ws.close()


async def test_disconnect_stops_session_and_cancels_approvals(
    runtime: tuple[RuntimeWsServer, str, RuntimeApp],
) -> None:
    server, token, app = runtime
    client = await _authed(server, token)
    rid = await client.send(
        "session.start", {"provider_id": "fake-scripted", "model_id": "fake-scripted-v1"}
    )
    await client.result(rid)
    await client.send("session.input_text", {"text": "ekle: kopacak bağlantı"})
    await client.next_event("approval.requested")
    await client.ws.close()
    for _ in range(200):
        if app.session is None and app.approval_gate.pending_count == 0:
            break
        await asyncio.sleep(0.01)
    assert app.session is None
    assert app.approval_gate.pending_count == 0
    assert await app.repository.count() == 0
