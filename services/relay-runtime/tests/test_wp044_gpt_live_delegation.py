"""WP-04.4: GPT-Live Responses delegation -> Kaiwen Agent -> approval -> SQLite -> UI.

Real: Relay's production provider composition, the kaiwen-gateway GPT-Live adapter (over a
loopback mock socket), LiveSession, kaiwen-agent ToolExecutor + approval gate, SQLite.
Mocked: only the OpenAI Live server (no key, no cost).

The mock *scripts* the delegation and the backend's function call. It proves protocol handling
and Relay's rules. It does NOT prove that real GPT-Live delegates these Turkish sentences,
which call the backend model makes, or what GPT-Live says: that is NOT_VERIFIED.
"""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import websockets

from relay_runtime.agent.tool_runtime import RelayToolRuntime
from relay_runtime.approvals.gate import ApprovalEvent, InteractiveApprovalGate
from relay_runtime.contracts.audio_frame import WireAudioFrame
from relay_runtime.emotion.engine import EmotionEngine, EmotionEvent
from relay_runtime.emotion.inference import UnavailableAdapter
from relay_runtime.observability.metrics import RuntimeMetrics
from relay_runtime.providers.openai_gateway import (
    LIVE_BACKEND_MODEL,
    MAX_BACKEND_RESPONSES_PER_SESSION,
    OPENAI_GPT_LIVE_PROVIDER_ID,
    build_gateway_provider,
)
from relay_runtime.storage.tasks_repository import TasksRepository
from relay_runtime.vehicle.bridge import VehicleBridge
from relay_runtime.voice.session import LiveSession

FAKE_KEY = "sk-test-" + "d" * 40
SESSION = "ses-live-delegation"


class MockLive:
    def __init__(self, tool: str = "tasks_add", arguments: str = '{"title": "Su içmek"}') -> None:
        self.tool = tool
        self.arguments = arguments
        self.received: list[dict[str, Any]] = []
        self.audio_chunks = 0
        self.reject_settings = False
        self.script_call = True
        self.url = ""
        self._ws: Any = None
        self._server: Any = None
        self._started = False

    async def start(self) -> None:
        self._server = await websockets.serve(self._handle, "127.0.0.1", 0)
        port = next(iter(self._server.sockets)).getsockname()[1]
        self.url = f"ws://127.0.0.1:{port}/v1/live/sessions"

    async def close(self) -> None:
        self._server.close()
        await self._server.wait_closed()

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.received if e["type"] == kind]

    async def send(self, event: dict[str, Any]) -> None:
        await self._ws.send(json.dumps(event))

    async def nested(self, delegation: str, event: dict[str, Any]) -> None:
        await self.send({"type": "response.event", "delegation_id": delegation, "event": event})

    async def delegate(self, delegation: str, call_id: str, arguments: str | None = None) -> None:
        response = {"id": f"resp_{delegation}"}
        await self.send(
            {
                "type": "session.delegation.created",
                "delegation": {"id": delegation, "target": "responses", **response},
            }
        )
        await self.nested(delegation, {"type": "response.created", "response": response})
        item = {
            "type": "function_call",
            "call_id": call_id,
            "name": self.tool,
            "arguments": arguments or self.arguments,
        }
        await self.nested(delegation, {"type": "response.output_item.done", "item": item})
        await self.nested(delegation, {"type": "response.completed", "response": response})

    async def _speak(self, text: str) -> None:
        await self.send({"type": "session.output_transcript.delta", "delta": text})
        pcm = base64.b64encode(b"\x00\x01" * 2400).decode()
        await self.send({"type": "session.output_audio.delta", "delta": pcm})

    async def _handle(self, ws: Any) -> None:
        self._ws = ws
        async for raw in ws:
            event = json.loads(raw)
            if event["type"] == "session.input_audio.append":
                self.audio_chunks += 1
                if not self._started:
                    self._started = True
                    if self.reject_settings:
                        await self.send(
                            {
                                "type": "error",
                                "error": {
                                    "code": "responses_validation_failed",
                                    "message": "model not accessible",
                                },
                            }
                        )
                    elif self.script_call:
                        await self.delegate("d1", "call_1")
                continue
            self.received.append(event)
            if event["type"] == "session.start":
                await self.send({"type": "session.started", "session": {"id": "sess_mock"}})
            elif event["type"] == "response.create":
                output = json.loads(self.of("response.item.create")[-1]["item"]["output"])
                await self._speak(
                    "Su içmek görevini ekledim." if output.get("ok") else "Eklenmedi."
                )


class Harness:
    def __init__(
        self, tmp_path: Path, server: MockLive, vehicle: VehicleBridge | None = None
    ) -> None:
        self.server = server
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.audio_out: list[WireAudioFrame] = []
        self.stop_reasons: list[str] = []
        self.repo = TasksRepository(tmp_path / "live.db")
        self.gate = InteractiveApprovalGate(self._on_approval, ttl_seconds=5.0)
        self.tools = RelayToolRuntime(
            repository=self.repo, approval_gate=self.gate, vehicle=vehicle
        )
        self.emotion = EmotionEngine(UnavailableAdapter, self._on_emotion)
        self.provider = build_gateway_provider(
            OPENAI_GPT_LIVE_PROVIDER_ID,
            session_id=SESSION,
            api_key=FAKE_KEY,
            model="gpt-live-1.1",
            tool_schemas=self.tools.provider_tool_schemas(),
            endpoint_url=server.url,
        )
        self.session = LiveSession(
            session_id=SESSION,
            provider=self.provider,
            tool_runtime=self.tools,
            approval_gate=self.gate,
            emotion=self.emotion,
            emit=self._emit,
            send_audio=self.audio_out.append,
            clear_audio=lambda: 0,
            metrics=RuntimeMetrics(),
            vehicle=vehicle,
        )
        self._seq = 0

    async def _emit(self, kind: str, payload: dict[str, Any], turn: int | None) -> None:
        self.events.append((kind, payload))

    async def _on_approval(self, event: ApprovalEvent) -> None:
        self.events.append((event.kind, event.payload))

    async def _on_emotion(self, event: EmotionEvent) -> None:
        return None

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [p for k, p in self.events if k == kind]

    async def wait_for(self, kind: str, count: int = 1) -> dict[str, Any]:
        await until(lambda: len(self.of(kind)) >= count)
        return self.of(kind)[count - 1]

    def speak(self, frames: int = 5) -> None:
        for _ in range(frames):
            self._seq += 1
            self.session.push_audio(WireAudioFrame(self._seq, 0, self._seq * 20, b"\x10\x00" * 320))

    def decide(self, requested: dict[str, Any], decision: str = "approve") -> Any:
        return self.gate.resolve(
            approval_id=requested["approval_id"],
            decision=decision,
            params_hash_echo=requested["params_hash"],
            session_id=SESSION,
        )

    def outputs(self) -> list[dict[str, Any]]:
        return [json.loads(e["item"]["output"]) for e in self.server.of("response.item.create")]


async def until(predicate: Any) -> None:
    async with asyncio.timeout(5):
        while not predicate():
            await asyncio.sleep(0.005)


@pytest.fixture
async def server() -> AsyncIterator[MockLive]:
    mock = MockLive()
    await mock.start()
    yield mock
    await mock.close()


@pytest.fixture
async def harness(tmp_path: Path, server: MockLive) -> AsyncIterator[Harness]:
    h = Harness(tmp_path, server)
    await h.session.start()
    yield h
    await h.session.stop("test_teardown")
    await h.emotion.close()
    h.repo.close()


@pytest.mark.integration
@pytest.mark.parametrize(
    "title",
    # Titles scripted for "Su içmeyi yapılacaklarıma ekle." and "Su içmek görevini oluştur."
    ["Su içmek", "Su iç"],
)
async def test_delegated_add_needs_approval_saves_then_continues_and_speaks(
    server: MockLive, harness: Harness, title: str
) -> None:
    server.arguments = json.dumps({"title": title})
    harness.speak()
    requested = await harness.wait_for("approval.requested")
    start = server.of("session.start")[0]["session"]
    assert start["delegation"]["type"] == "responses"
    backend = start["delegation"]["responses"]
    assert backend["model"] == LIVE_BACKEND_MODEL
    assert [t["name"] for t in backend["tools"]] == ["tasks_add", "tasks_list"]
    assert requested["target"] == {"title": title}
    assert await harness.repo.count() == 0, "nothing is written before approval"
    assert server.of("response.item.create") == [], "no result before the decision"

    chunks = server.audio_chunks
    harness.speak()  # the microphone keeps streaming while the approval is pending
    await until(lambda: server.audio_chunks > chunks)

    harness.decide(requested)
    await until(lambda: bool(server.of("response.create")))
    assert await harness.repo.count() == 1
    snapshot = await harness.wait_for("tasks.snapshot")
    assert [t["title"] for t in snapshot["tasks"]] == [title]
    assert harness.outputs()[0]["ok"] is True
    assert server.of("response.item.create")[0]["item"]["call_id"] == "call_1"
    assert len(server.of("response.create")) == 1
    assert server.of("conversation.item.create") == []  # Realtime shape is never used on Live
    await until(lambda: bool(harness.audio_out))
    await until(lambda: "result_sent" in [p["stage"] for p in harness.of("tool.stage")])
    caps = harness.session.capabilities()
    assert caps["tool_calling"] is True and caps["tool_mode"] == "responses_delegation"


@pytest.mark.integration
@pytest.mark.security
async def test_denied_delegated_add_writes_nothing_and_tells_the_backend(
    server: MockLive, harness: Harness
) -> None:
    harness.speak()
    harness.decide(await harness.wait_for("approval.requested"), "deny")
    await until(lambda: bool(server.of("response.create")))
    assert harness.outputs() == [{"ok": False, "error_code": "TOOL_DENIED"}]
    assert await harness.repo.count() == 0
    assert harness.of("tasks.snapshot") == []


@pytest.mark.integration
async def test_delegated_list_needs_no_approval(server: MockLive, harness: Harness) -> None:
    server.tool, server.arguments = "tasks_list", "{}"
    await harness.repo.add(
        owner_id="relay-local-user",
        title="Su içmek",
        notes=None,
        due_at=None,
        idempotency_key="seed",
    )
    harness.speak()
    await until(lambda: bool(server.of("response.create")))
    assert harness.of("approval.requested") == []
    assert [t["title"] for t in harness.outputs()[0]["tasks"]] == ["Su içmek"]


@pytest.mark.integration
@pytest.mark.security
async def test_repeated_call_runs_once(server: MockLive, harness: Harness) -> None:
    harness.speak()
    requested = await harness.wait_for("approval.requested")
    await server.delegate("d1", "call_1")  # provider replays the same call
    await asyncio.sleep(0.1)
    assert len(harness.of("approval.requested")) == 1
    harness.decide(requested)
    await until(lambda: bool(server.of("response.create")))
    await server.delegate("d1", "call_1")
    await asyncio.sleep(0.1)
    assert await harness.repo.count() == 1
    assert len(server.of("response.item.create")) == 1


@pytest.mark.integration
@pytest.mark.security
async def test_interrupt_cancels_the_pending_add_and_late_approval_does_nothing(
    server: MockLive, harness: Harness
) -> None:
    harness.speak()
    requested = await harness.wait_for("approval.requested")
    await harness.session.interrupt()
    assert (await harness.wait_for("approval.resolved"))["status"] == "cancelled"
    assert not harness.decide(requested).ok
    await until(lambda: bool(server.of("response.create")))
    assert all(output["ok"] is False for output in harness.outputs())
    assert len(harness.outputs()) == 1, "the stale result is not sent a second time"
    assert await harness.repo.count() == 0


@pytest.mark.integration
@pytest.mark.security
async def test_failed_backend_response_cancels_the_approval_and_is_visible(
    server: MockLive, harness: Harness
) -> None:
    server.script_call = False
    harness.speak()
    await until(lambda: server.audio_chunks > 0)
    await server.nested("d1", {"type": "response.created", "response": {"id": "r"}})
    item = {
        "type": "function_call",
        "call_id": "c",
        "name": "tasks_add",
        "arguments": server.arguments,
    }
    await server.nested("d1", {"type": "response.output_item.done", "item": item})
    requested = await harness.wait_for("approval.requested")
    await server.nested("d1", {"type": "response.failed", "response": {"id": "r"}})
    assert (await harness.wait_for("approval.resolved"))["status"] == "cancelled"
    error = await harness.wait_for("error.public")
    assert error["code"] == "TOOL_FAILED"
    assert not harness.decide(requested).ok
    assert await harness.repo.count() == 0
    assert server.of("response.create") == []


@pytest.mark.integration
async def test_rejected_backend_settings_are_visible_and_tools_are_withdrawn(
    server: MockLive, harness: Harness
) -> None:
    server.reject_settings = True
    harness.speak()
    error = await harness.wait_for("error.public")
    assert error["code"] == "TOOL_BACKEND_UNAVAILABLE"
    await until(
        lambda: any(p.get("reason") == "tool_backend_rejected" for p in harness.of("session.state"))
    )
    caps = harness.session.capabilities()
    assert caps["tool_calling"] is False and caps["tool_mode"] == "none" and caps["tools"] == []
    assert harness.session.active, "the voice session stays open"


async def _use_up_budget(server: MockLive, count: int) -> None:
    for index in range(count):
        response = {"id": f"r{index}"}
        await server.nested(f"b{index}", {"type": "response.created", "response": response})
        await server.nested(f"b{index}", {"type": "response.completed", "response": response})


@pytest.mark.integration
@pytest.mark.security
async def test_session_closes_when_the_last_allowed_backend_response_completes(
    server: MockLive, harness: Harness
) -> None:
    server.script_call = False
    harness.speak()
    await until(lambda: server.audio_chunks > 0)
    await _use_up_budget(server, MAX_BACKEND_RESPONSES_PER_SESSION - 1)
    await asyncio.sleep(0.1)
    assert harness.session.active
    await server.nested("last", {"type": "response.created", "response": {"id": "x"}})
    await server.nested("last", {"type": "response.completed", "response": {"id": "x"}})
    await until(lambda: not harness.session.active)
    summary = harness.session.provider_summary()
    assert summary["backend_responses"] == MAX_BACKEND_RESPONSES_PER_SESSION
    assert any(p.get("reason") == "live_limit_reached" for p in harness.of("session.state"))


@pytest.mark.integration
@pytest.mark.security
async def test_last_response_with_a_call_saves_after_approval_but_requests_no_further_response(
    server: MockLive, harness: Harness
) -> None:
    server.script_call = False
    harness.speak()
    await until(lambda: server.audio_chunks > 0)
    await _use_up_budget(server, MAX_BACKEND_RESPONSES_PER_SESSION - 1)
    await server.delegate("last", "call_last")
    requested = await harness.wait_for("approval.requested")
    await asyncio.sleep(0.1)
    assert harness.session.active, "the pending approval may still be answered"
    harness.decide(requested)
    await until(lambda: not harness.session.active)
    assert await harness.repo.count() == 1
    assert harness.of("tasks.snapshot")
    assert server.of("response.item.create") == [] and server.of("response.create") == []
