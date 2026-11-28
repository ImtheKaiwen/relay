"""The web emotion service: auth, isolation, limits, failure and cleanup (WP-05D.5).

A stub model that labels a stream by the audio it has seen stands in for the classifier.
"""

from __future__ import annotations

import asyncio
import json
import struct
from collections.abc import AsyncIterator
from typing import Any

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.typing import Origin

from relay_runtime.emotion import web_service
from relay_runtime.emotion.adapters.ser_v5 import build_manifest
from relay_runtime.emotion.contract import RawInference
from relay_runtime.emotion.engine import CONSENT_VERSION
from relay_runtime.emotion.web_service import EmotionService, Settings

pytestmark = pytest.mark.integration

TOKEN = "test-token-" + "x" * 24
HIGH, LOW = 16000, 2000  # sample values that make the stub answer differently


class StubModel:
    def __init__(self, fail: int = 0) -> None:
        self.manifest = build_manifest()
        self.fail = fail
        self.loads = 0
        self.streams: list[list[int]] = []

    def load(self) -> None:
        if self.fail:
            self.fail -= 1
            raise RuntimeError("boom")
        self.loads += 1

    def stream(self) -> list[int]:
        self.streams.append([])
        return self.streams[-1]

    def analyze(self, stream: list[int], pcm: bytes, *, refill: bool, stride: int) -> RawInference:
        value = struct.unpack_from("<h", pcm, len(pcm) - 2)[0]
        stream.append(value)
        if value == 0:
            return RawInference(None, None, "silence")
        return RawInference("happy" if value > 10000 else "sad", 0.8, "usable")


@pytest.fixture
async def running() -> AsyncIterator[tuple[EmotionService, StubModel, str]]:
    model = StubModel()
    service = EmotionService(model, Settings(token=TOKEN, max_sessions=3))
    port = await service.start("127.0.0.1", 0)
    while service.model_status != "ready":
        await asyncio.sleep(0.01)
    yield service, model, f"ws://127.0.0.1:{port}"
    await service.close()


async def _start(url: str, **override: Any) -> Any:
    ws = await connect(url)
    start = {
        "type": "start",
        "token": TOKEN,
        "consent_version": CONSENT_VERSION,
        "local_analysis_consent": True,
    } | override
    await ws.send(json.dumps(start))
    return ws


async def _json(ws: Any) -> dict[str, Any]:
    return json.loads(await asyncio.wait_for(ws.recv(), 5.0))


async def _closed_with(ws: Any) -> int:
    with pytest.raises(ConnectionClosed):
        while True:
            await asyncio.wait_for(ws.recv(), 5.0)
    return int(ws.close_code)


async def _speak(ws: Any, value: int, ms: int = 4000) -> None:
    chunk = struct.pack("<h", value) * 3200  # 200 ms
    for _ in range(ms // 200):
        await ws.send(chunk)


async def test_each_session_gets_only_its_own_results(running: Any) -> None:
    service, model, url = running
    first, second = await _start(url), await _start(url)
    ids = [(await _json(ws))["session_id"] for ws in (first, second)]
    assert ids[0] != ids[1]
    await asyncio.gather(_speak(first, HIGH), _speak(second, LOW))
    a, b = await _json(first), await _json(second)
    assert (a["session_id"], a["emotion"], a["validity"]) == (ids[0], "happy", "valid")
    assert (b["session_id"], b["emotion"]) == (ids[1], "sad")
    assert a["confidence"] is None and a["model_status"] == "ready" and a["valid_for_ms"] > 0
    assert set(model.streams[0]) == {HIGH} and set(model.streams[1]) == {LOW}
    assert model.loads == 1, "one shared model, never reloaded per session"
    await first.close()
    await second.close()
    for _ in range(100):
        if service.session_count == 0:
            break
        await asyncio.sleep(0.01)
    assert service.session_count == 0, "closing a connection discards its buffers"


async def test_silence_is_neutral(running: Any) -> None:
    _, _, url = running
    ws = await _start(url)
    await _json(ws)
    await _speak(ws, 0)
    result = await _json(ws)
    assert (result["emotion"], result["validity"]) == ("neutral", "no_speech")
    await ws.close()


@pytest.mark.security
@pytest.mark.parametrize(
    ("override", "code"),
    [
        ({"token": "wrong" * 8}, web_service.UNAUTHORIZED),
        ({"local_analysis_consent": False}, web_service.BAD_REQUEST),
        ({"consent_version": "emotion-consent-v1"}, web_service.BAD_REQUEST),
        ({"type": "audio"}, web_service.BAD_REQUEST),
    ],
)
async def test_without_token_and_consent_nothing_is_accepted(
    running: Any, override: dict[str, Any], code: int
) -> None:
    service, model, url = running
    ws = await _start(url, **override)
    assert await _closed_with(ws) == code
    assert service.session_count == 0 and model.streams == []


@pytest.mark.security
async def test_a_browser_origin_that_is_not_listed_is_refused(running: Any) -> None:
    _, _, url = running
    with pytest.raises(InvalidStatus):
        await connect(url, origin=Origin("https://elsewhere.example"))


async def test_session_limit_and_message_limits(running: Any) -> None:
    _, _, url = running
    open_sockets = [await _start(url) for _ in range(3)]
    for ws in open_sockets:
        await _json(ws)
    extra = await _start(url)
    assert await _closed_with(extra) == web_service.FULL
    await open_sockets[0].send(bytes(web_service.MAX_MESSAGE_BYTES + 2))
    assert await _closed_with(open_sockets[0]) == 1009
    for _ in range(40):  # 8 s of audio at once
        await open_sockets[1].send(bytes(6400))
    assert await _closed_with(open_sockets[1]) == web_service.BAD_REQUEST
    await open_sockets[2].close()


async def test_an_idle_session_is_closed() -> None:
    service = EmotionService(StubModel(), Settings(token=TOKEN, idle_timeout_s=0.2))
    port = await service.start("127.0.0.1", 0)
    while service.model_status != "ready":
        await asyncio.sleep(0.01)
    ws = await _start(f"ws://127.0.0.1:{port}")
    await _json(ws)
    assert await _closed_with(ws) == 1000
    await service.close()


async def test_a_model_that_cannot_load_is_reported_not_hidden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(web_service, "LOAD_RETRY_DELAYS_S", ())
    service = EmotionService(StubModel(fail=5), Settings(token=TOKEN))
    port = await service.start("127.0.0.1", 0)
    while service.model_status == "loading":
        await asyncio.sleep(0.01)
    assert service.model_status == "unavailable"
    ws = await _start(f"ws://127.0.0.1:{port}")
    assert await _closed_with(ws) == web_service.UNAVAILABLE
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(b"GET /healthz HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
    assert b" 503 " in await reader.readline()
    writer.close()
    await service.close()


async def test_a_failed_load_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(web_service, "LOAD_RETRY_DELAYS_S", (0.01,))
    service = EmotionService(StubModel(fail=1), Settings(token=TOKEN))
    await service.start("127.0.0.1", 0)
    for _ in range(200):
        if service.model_status == "ready":
            break
        await asyncio.sleep(0.01)
    assert service.model_status == "ready"
    await service.close()


def test_a_short_token_is_refused() -> None:
    with pytest.raises(ValueError):
        Settings(token="short")
