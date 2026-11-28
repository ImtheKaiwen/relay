"""GPT-Live end to end against a mock that behaves like the documented service.

Unlike the permissive mock, ``PacedLive`` acts only when the audio stream KEEPS ARRIVING after
speech (silence included), as the live-conversations guide requires. It then delegates, calls
the scripted tool, waits for the output and ``response.create``, and speaks from the result.
It proves Relay's protocol and pipeline. It does not prove what real GPT-Live hears or says.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from relay_runtime.contracts.audio_frame import WireAudioFrame
from relay_runtime.providers.wire_trace import peak_of
from relay_runtime.vehicle.bridge import VehicleBridge
from relay_runtime.voice import session as session_module
from tests.test_vehicle_providers import STATE
from tests.test_wp044_gpt_live_delegation import Harness, MockLive, until

pytestmark = pytest.mark.integration

SILENCE_NEEDED = 25  # 500 ms of continued stream after speech


class Ui:
    """Answers every command of every request, as the controller does."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.bridge = VehicleBridge(self.publish, approval_pending=lambda _s: False)

    def publish(self, session_id: str, turn_id: int, payload: dict[str, Any]) -> bool:
        self.requests.append(payload)
        results = [
            {"ok": False, "error": "unsupported", "target": "trunk"}
            if c.get("target") == "trunk"
            else {"ok": True, "changed": True, "targets": []}
            for c in payload["commands"]
        ]
        asyncio.get_running_loop().call_soon(
            self.bridge.resolve,
            session_id,
            payload["vehicle_request_id"],
            {"results": results, "state": STATE},
        )
        return True


class PacedLive(MockLive):
    def __init__(self, calls: list[tuple[str, str]]) -> None:
        super().__init__()
        self.calls = calls  # (tool, arguments) per utterance
        self.heard = 0
        self.silent = 0
        self.utterances = 0
        self.responses = 0

    async def _handle(self, ws: Any) -> None:
        self._ws = ws
        async for raw in ws:
            event = json.loads(raw)
            kind = event["type"]
            if kind == "session.input_audio.append":
                await self._hear(event["audio"])
                continue
            self.received.append(event)
            if kind == "session.start":
                await self.send({"type": "session.started", "session": {"id": "sess"}})
            elif kind == "response.create":
                await self._continue()

    async def _hear(self, audio: str) -> None:
        import base64  # noqa: PLC0415 - only the mock needs it

        self.audio_chunks += 1
        if peak_of(base64.b64decode(audio)) > 100:
            self.heard += 1
            self.silent = 0
            return
        if not self.heard:
            return
        self.silent += 1
        if self.silent == SILENCE_NEEDED and self.utterances < len(self.calls):
            self.heard = 0
            await self._act(*self.calls[self.utterances])
            self.utterances += 1

    async def _act(self, tool: str, arguments: str) -> None:
        await self.send({"type": "session.input_transcript.delta", "delta": "Sürücü kapısını aç"})
        self.tool = tool
        await self._backend(
            f"d{self.utterances}",
            {
                "type": "function_call",
                "call_id": f"call_{self.utterances}",
                "name": tool,
                "arguments": arguments,
            },
        )

    async def _backend(self, delegation: str, item: dict[str, Any] | None) -> None:
        self.responses += 1
        response = {"id": f"resp_{self.responses}"}
        if item is not None:
            await self.send(
                {
                    "type": "session.delegation.created",
                    "delegation": {"id": delegation, "target": "responses", **response},
                }
            )
        await self.nested(delegation, {"type": "response.created", "response": response})
        if item is not None:
            await self.nested(delegation, {"type": "response.output_item.done", "item": item})
        usage = {"input_tokens": 100, "output_tokens": 20}
        await self.nested(
            delegation, {"type": "response.completed", "response": {**response, "usage": usage}}
        )

    async def _continue(self) -> None:
        output = json.loads(self.of("response.item.create")[-1]["item"]["output"])
        await self._backend(f"d{self.utterances - 1}", None)
        text = "Sürücü kapısı açılıyor." if output.get("ok") else "Bu desteklenmiyor."
        await self.send({"type": "session.output_transcript.delta", "delta": text})
        await self.send({"type": "session.usage.updated", "usage": {"seconds": 7}})


async def _utter(harness: Harness, frames: int = 15) -> None:
    """Speech at real-time pace, then the microphone is CLOSED: nothing more is pushed."""
    payload = b"\x00\x20\x00\xe0" * 160
    for _ in range(frames):
        harness._seq += 1  # pyright: ignore[reportPrivateUsage]
        seq = harness._seq  # pyright: ignore[reportPrivateUsage]
        harness.session.push_audio(WireAudioFrame(seq, 0, seq * 20, payload))
        await asyncio.sleep(0.02)


def _command(*actions: dict[str, Any]) -> tuple[str, str]:
    return "vehicle_control", json.dumps({"commands": list(actions)})


DRIVER = {"type": "set_opening", "target": "door.driver", "percent": 100}


@pytest.fixture
async def live(tmp_path: Path) -> AsyncIterator[Any]:
    opened: list[tuple[Harness, PacedLive]] = []

    async def open_with(calls: list[tuple[str, str]]) -> tuple[Harness, PacedLive, Ui]:
        server = PacedLive(calls)
        await server.start()
        ui = Ui()
        harness = Harness(tmp_path, server, vehicle=ui.bridge)
        await harness.session.start()
        await until(lambda: any(p["state"] == "ready" for p in harness.of("session.state")))
        opened.append((harness, server))
        return harness, server, ui

    yield open_with
    for harness, server in opened:
        await harness.session.stop("test_teardown")
        await harness.emotion.close()
        harness.repo.close()
        await server.close()


async def test_audio_keeps_flowing_before_and_after_the_microphone(live: Any) -> None:
    harness, server, _ = await live([])
    # Before the microphone is opened at all.
    await until(lambda: server.audio_chunks > 20)
    await _utter(harness)
    after_speech = server.audio_chunks
    await asyncio.sleep(0.6)
    # About 50 frames a second continue after it is closed (allow a slow machine).
    assert server.audio_chunks - after_speech >= 15
    summary = harness.session.summary()
    assert summary["mic_frames"] == 15 and summary["silence_frames"] > 20
    assert summary["mic_signal_frames"] == 15, "silence is never counted as the user's voice"


async def test_speaking_then_closing_the_microphone_still_moves_the_car(live: Any) -> None:
    harness, server, ui = await live([_command(DRIVER)])
    await _utter(harness)
    await until(lambda: bool(server.of("response.create")))
    assert ui.requests[0]["commands"] == [DRIVER]
    output = harness.outputs()[0]
    assert output["results"][0]["command"] == DRIVER
    await until(lambda: any(e[0] == "transcript.delta" for e in harness.events[-6:]))
    speakers = [p["speaker"] for p in harness.of("transcript.delta")]
    assert "user" in speakers and "assistant" in speakers
    assert harness.of("approval.requested") == []
    await asyncio.sleep(0.1)
    summary = harness.session.summary()
    # One vehicle request = two backend responses: the call, then the words about its result.
    assert summary["backend_responses_total"] == 2
    assert summary["delegations"] == 1
    assert summary["input_tokens"] == 200 and summary["output_tokens"] == 40
    assert summary["usage_seconds"] == 7
    assert summary["tool_call_ms"] <= summary["tool_result_ms"] <= summary["spoken_after_result_ms"]


async def test_several_requests_in_one_session_each_cost_two_backend_responses(live: Any) -> None:
    calls = [
        _command(DRIVER, {"type": "set_light", "light": "headlights.low", "on": True}),
        ("vehicle_status", "{}"),
        _command({"type": "set_opening", "target": "trunk", "percent": 100}),
    ]
    harness, server, ui = await live(calls)
    for index in range(3):
        await _utter(harness)
        await until(lambda n=index: len(server.of("response.create")) > n)
    await asyncio.sleep(0.1)
    assert [len(r["commands"]) for r in ui.requests] == [2, 0, 1]
    assert harness.session.summary()["backend_responses_total"] == 6
    assert harness.session.active


async def test_a_task_still_asks_for_approval_on_the_same_path(live: Any) -> None:
    harness, server, ui = await live([("tasks_add", '{"title": "Lastik"}')])
    await _utter(harness)
    requested = await harness.wait_for("approval.requested")
    assert await harness.repo.count() == 0 and ui.requests == []
    harness.decide(requested)
    await until(lambda: bool(server.of("response.create")))
    assert await harness.repo.count() == 1


async def test_after_its_own_words_gpt_live_is_listening_again(
    live: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_module, "SPOKEN_QUIET_S", 0.2)
    harness, server, _ = await live([])
    await server.send({"type": "session.output_transcript.delta", "delta": "Merhaba, "})
    await server.send({"type": "session.output_transcript.delta", "delta": "duyuyorum."})
    await until(lambda: harness.of("session.state")[-1]["state"] == "speaking")
    await until(lambda: harness.of("session.state")[-1]["state"] == "listening")


async def test_realtime_is_not_given_silence(tmp_path: Path) -> None:
    from tests.mock_openai import MockRealtimeServer  # noqa: PLC0415
    from tests.test_gateway_live_integration import LiveHarness  # noqa: PLC0415

    server = MockRealtimeServer(tool=None)
    await server.start()
    harness = LiveHarness(tmp_path, server)
    await harness.session.start()
    try:
        await asyncio.sleep(0.5)
        assert server.of("input_audio_buffer.append") == []
        assert harness.session.summary()["silence_frames"] == 0
    finally:
        await harness.session.stop("test_teardown")
        await harness.emotion.close()
        harness.repo.close()
        await server.close()
