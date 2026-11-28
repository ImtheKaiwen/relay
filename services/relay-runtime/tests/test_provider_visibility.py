"""A real provider session must never end up doing nothing without saying so (mock OpenAI)."""

from __future__ import annotations

import asyncio
import json
import struct
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from relay_runtime.composition.root import RuntimeApp, RuntimeOptions
from relay_runtime.contracts.audio_frame import WireAudioFrame
from relay_runtime.ipc.ws_server import RuntimeWsServer
from relay_runtime.providers import catalog
from relay_runtime.providers.openai_gateway import build_gateway_provider
from relay_runtime.providers.pricing import LIVE_NOTICE_VERSION
from relay_runtime.providers.wire_trace import classify
from relay_runtime.voice import session as session_module
from tests.mock_openai import MockRealtimeServer
from tests.test_gateway_live_integration import LiveHarness
from tests.test_wp044_gpt_live_delegation import MockLive
from tests.test_ws_server import ORIGIN, Client, _authed

pytestmark = pytest.mark.integration

TOKEN = "t" * 64


async def test_a_clean_close_by_the_provider_is_reported_and_ends_the_session(
    tmp_path: Path,
) -> None:
    server = MockRealtimeServer(tool=None)
    await server.start()
    h = LiveHarness(tmp_path, server)
    await h.session.start()
    try:
        async with asyncio.timeout(5):
            while not server.of("session.update"):
                await asyncio.sleep(0.01)
        for socket in list(server.sockets):
            await socket.close(code=1000)
        async with asyncio.timeout(5):
            while not any(p["state"] == "stopped" for p in h.of("session.state")):
                await asyncio.sleep(0.01)
        assert [e["code"] for e in h.of("error.public")] == ["PROVIDER_CLOSED"]
        assert h.of("session.state")[-1]["reason"] == "provider_closed"
    finally:
        await h.session.stop("test_teardown")
        await h.emotion.close()
        h.repo.close()
        await server.close()


# ------------------------------------------------------------ the full path, as the app builds it
@pytest.fixture
async def live(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Any]:
    """RuntimeApp + real WebSocket + catalog + consent + Relay's own provider construction.

    Only OpenAI's address is replaced by a loopback mock; the key works nowhere.
    """
    mocks: list[Any] = []
    app = RuntimeApp(RuntimeOptions(data_dir=tmp_path, allow_live=True))
    app.secrets.set_openai_key("sk-test-" + "v" * 40)
    server = RuntimeWsServer(token=TOKEN, handler=app, allowed_origins=frozenset({ORIGIN}))
    await server.start()

    async def open_session(provider_id: str, model_id: str, mock: Any) -> Client:
        await mock.start()
        mocks.append(mock)

        def build(chosen: str, **kwargs: Any) -> Any:
            return build_gateway_provider(chosen, **kwargs, endpoint_url=mock.url)

        monkeypatch.setattr(catalog, "build_gateway_provider", build)
        client = await _authed(server, TOKEN)
        consent = {"notice_version": LIVE_NOTICE_VERSION, "max_duration_s": 60}
        rid = await client.send(
            "session.start",
            {"provider_id": provider_id, "model_id": model_id, "live_consent": consent},
        )
        assert (await client.result(rid))["ok"]
        return client

    yield app, open_session, tmp_path
    await app.shutdown()
    await server.close()
    for mock in mocks:
        await mock.close()


async def _speak(client: Client, frames: int, amplitude: int = 6000) -> None:
    payload = struct.pack("<320h", *([amplitude, -amplitude] * 160))
    for seq in range(1, frames + 1):
        await client.ws.send(WireAudioFrame(seq, 0, seq * 20, payload).encode())
        await asyncio.sleep(0.012)


async def _stop(client: Client) -> None:
    await client.result(await client.send("session.stop"))


def _log(tmp_path: Path, event: str) -> dict[str, Any]:
    lines = (tmp_path / "diagnostics.log").read_text(encoding="utf-8").splitlines()
    return [e for e in map(json.loads, lines) if e["event"] == event][-1]


async def _realtime(open_session: Any) -> tuple[Client, MockRealtimeServer]:
    mock = MockRealtimeServer(tool=None)
    client = await open_session("openai-realtime-gateway", "gpt-realtime", mock)
    # "Ready" is announced only after the provider confirmed the session.
    await client.next_event("session.state", state="ready", timeout=5)
    return client, mock


async def test_ui_audio_reaches_the_provider_and_the_log_proves_it_without_content(
    live: Any,
) -> None:
    _, open_session, tmp_path = live
    client, mock = await _realtime(open_session)
    await _speak(client, 50)
    async with asyncio.timeout(5):
        while len(mock.of("input_audio_buffer.append")) < 50:
            await asyncio.sleep(0.01)
    await _stop(client)
    summary = _log(tmp_path, "session.summary")
    assert summary["mic_frames"] == 50 and summary["mic_signal_frames"] == 50
    assert summary["mic_forwarded"] == 50 and summary["sent_audio_chunks"] == 50
    assert summary["sent_audio_bytes"] == 50 * 960, "20 ms of 24 kHz PCM16"
    assert summary["sent_audio_peak"] > 5000 and "ready_ms" in summary
    text = (tmp_path / "diagnostics.log").read_text(encoding="utf-8")
    assert "sk-test" not in text and '"audio"' not in text


async def test_gpt_live_audio_path(live: Any) -> None:
    _, open_session, tmp_path = live
    mock = MockLive()
    mock.script_call = False
    client = await open_session("openai-gpt-live-gateway", "gpt-live-1", mock)
    await client.next_event("session.state", state="ready", timeout=5)
    await _speak(client, 30)
    async with asyncio.timeout(5):
        while mock.audio_chunks < 30:
            await asyncio.sleep(0.01)
    await _stop(client)
    summary = _log(tmp_path, "session.summary")
    assert summary["sent_audio_chunks"] == 30
    assert "session.started:1" in summary["received_events"]


@pytest.mark.parametrize(
    ("audio", "expected"),
    [
        (None, "NO_MICROPHONE_AUDIO"),
        (0, "MICROPHONE_SILENT"),
        (6000, "PROVIDER_HEARD_NO_SPEECH"),
    ],
)
async def test_a_session_that_did_nothing_names_the_first_broken_layer(
    live: Any, monkeypatch: pytest.MonkeyPatch, audio: int | None, expected: str
) -> None:
    monkeypatch.setattr(session_module, "MIN_DIAGNOSED_S", 0.0)
    _, open_session, tmp_path = live
    client, _ = await _realtime(open_session)
    if audio is not None:
        await _speak(client, 10, audio)
        await asyncio.sleep(0.2)
    await _stop(client)
    error = await client.next_event("error.public", timeout=5)
    assert error["payload"]["code"] == expected
    assert _log(tmp_path, "session.summary")["code"] == expected


@pytest.mark.parametrize(
    ("kind", "code", "expected"),
    [
        ("invalid_request_error", "invalid_api_key", "KEY_INVALID"),
        ("insufficient_quota", "insufficient_quota", "PROVIDER_QUOTA"),
        ("invalid_request_error", "model_not_found", "MODEL_NOT_AUTHORIZED"),
        ("server_error", "server_error", "PROVIDER_UNAVAILABLE"),
    ],
)
async def test_provider_errors_are_named_for_the_user(
    live: Any, kind: str, code: str, expected: str
) -> None:
    _, open_session, tmp_path = live
    client, mock = await _realtime(open_session)
    await mock.send_event(
        {"type": "error", "error": {"type": kind, "code": code, "message": "private detail"}}
    )
    event = await client.next_event("error.public", timeout=5)
    assert event["payload"]["code"] == expected
    await client.next_event("session.state", state="stopped", timeout=5)
    assert "private detail" not in (tmp_path / "diagnostics.log").read_text(encoding="utf-8")


def test_connection_failures_are_classified_without_keeping_the_message() -> None:
    assert classify("server rejected WebSocket connection: HTTP 401") == "KEY_INVALID"
    assert classify("server rejected WebSocket connection: HTTP 403") == "MODEL_NOT_AUTHORIZED"
    assert classify("TimeoutError timed out during opening handshake") == "PROVIDER_TIMEOUT"
    assert classify("OSError getaddrinfo failed") == "PROVIDER_UNAVAILABLE"
