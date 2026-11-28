"""Relay ↔ kaiwen-gateway semantic bridge ↔ kaiwen-agent, against a mocked OpenAI socket.

Real components: kaiwen-gateway ``OpenAIRealtimeMediaAdapter`` (real WebSocket client,
resampling, semantic channel), ``VoiceBridgeSession``, Relay ``LiveSession`` /
``GatewaySemanticProvider``, kaiwen-agent ``ToolExecutor`` with the interactive
approval gate, and the SQLite task repository.
Mocked component: the OpenAI Realtime server (``tests/mock_openai.py``, loopback, no
key, no paid traffic).

Scenario (WP-02 §6): "Yapılacaklar listeme yarın Renault sunumunu ekle." →
function call ``tasks_add`` → approval card → approve → SQLite row → tool result
sent back → assistant continues speaking in the same session.
"""

from __future__ import annotations

import asyncio
import json
import logging
import struct
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from kaiwen_gateway.adapters.openai_realtime import (
    OpenAIRealtimeConfig,
    OpenAIRealtimeMediaAdapter,
)

from relay_runtime.agent.tool_runtime import RelayToolRuntime
from relay_runtime.approvals.gate import ApprovalEvent, InteractiveApprovalGate
from relay_runtime.contracts.audio_frame import WireAudioFrame
from relay_runtime.contracts.envelope import ErrorCode, LiveConsent
from relay_runtime.emotion.engine import EmotionEngine, EmotionEvent
from relay_runtime.emotion.inference import UnavailableAdapter
from relay_runtime.observability.metrics import RuntimeMetrics
from relay_runtime.observability.redaction import configure_logging
from relay_runtime.providers.catalog import ProviderCatalog
from relay_runtime.providers.openai_gateway import (
    ASSISTANT_INSTRUCTIONS,
    OPENAI_GPT_LIVE_PROVIDER_ID,
    OPENAI_REALTIME_DESCRIPTOR,
    OPENAI_REALTIME_PROVIDER_ID,
    GatewaySemanticProvider,
    build_tool_declarations,
)
from relay_runtime.storage.tasks_repository import TasksRepository
from relay_runtime.vehicle.bridge import VehicleBridge
from relay_runtime.voice.session import LiveSession
from tests.mock_openai import MockRealtimeServer, ToolScript

FAKE_KEY = "sk-test-" + "c" * 40  # canary: must never appear in events or logs
SESSION = "ses-live-test"


def mic_frame(seq: int) -> WireAudioFrame:
    payload = struct.pack("<320h", *([6000, -6000] * 160))
    return WireAudioFrame(sequence=seq, turn_id=0, timestamp_ms=seq * 20, payload=payload)


class LiveHarness:
    def __init__(
        self,
        tmp_path: Path,
        server: MockRealtimeServer,
        *,
        ttl: float = 5.0,
        emotion: EmotionEngine | None = None,
        vehicle: VehicleBridge | None = None,
    ) -> None:
        self.server = server
        self.events: list[tuple[str, dict[str, Any], int | None]] = []
        self.audio_out: list[WireAudioFrame] = []
        self.repo = TasksRepository(tmp_path / "live.db")
        self.metrics = RuntimeMetrics()
        self.gate = InteractiveApprovalGate(self._on_approval, ttl_seconds=ttl)
        self.tools = RelayToolRuntime(
            repository=self.repo, approval_gate=self.gate, vehicle=vehicle
        )
        self.emotion = emotion or EmotionEngine(UnavailableAdapter, self._on_emotion)
        declarations, reverse = build_tool_declarations(self.tools.provider_tool_schemas())
        self.adapter = OpenAIRealtimeMediaAdapter(
            call_id=SESSION,
            tenant_id="relay-local",
            config=OpenAIRealtimeConfig(
                api_key=FAKE_KEY,
                endpoint_url=server.url,
                instructions=ASSISTANT_INSTRUCTIONS,
                enable_semantic_events=True,
                tools=declarations,
            ),
        )
        self.provider = GatewaySemanticProvider(
            OPENAI_REALTIME_DESCRIPTOR, self.adapter, tool_names=reverse
        )
        self.stopped = 0
        self.session = LiveSession(
            session_id=SESSION,
            provider=self.provider,
            tool_runtime=self.tools,
            approval_gate=self.gate,
            emotion=self.emotion,
            emit=self._emit,
            send_audio=self.audio_out.append,
            clear_audio=lambda: 0,
            metrics=self.metrics,
            on_stopped=self._on_stopped,
            vehicle=vehicle,
        )

    def _on_stopped(self) -> None:
        self.stopped += 1

    async def _emit(self, kind: str, payload: dict[str, Any], turn: int | None) -> None:
        self.events.append((kind, payload, turn))

    async def _on_approval(self, event: ApprovalEvent) -> None:
        self.events.append((event.kind, event.payload, event.turn_id))

    async def _on_emotion(self, event: EmotionEvent) -> None:
        return None

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [payload for k, payload, _ in self.events if k == kind]

    async def wait_for(self, kind: str, count: int = 1, timeout: float = 5.0) -> dict[str, Any]:
        async with asyncio.timeout(timeout):
            while len(self.of(kind)) < count:
                await asyncio.sleep(0.005)
        return self.of(kind)[count - 1]

    async def speak(self, frames: int = 5) -> None:
        for seq in range(frames):
            self.session.push_audio(mic_frame(seq))

    def approve(self, requested: dict[str, Any], decision: str = "approve") -> None:
        outcome = self.gate.resolve(
            approval_id=requested["approval_id"],
            decision=decision,
            params_hash_echo=requested["params_hash"],
            session_id=SESSION,
        )
        assert outcome.ok


@pytest.fixture
async def server() -> AsyncIterator[MockRealtimeServer]:
    srv = MockRealtimeServer()
    await srv.start()
    yield srv
    await srv.close()


async def _make(tmp_path: Path, server: MockRealtimeServer) -> LiveHarness:
    h = LiveHarness(tmp_path, server)
    await h.session.start()
    return h


async def _teardown(h: LiveHarness) -> None:
    await h.session.stop("test_teardown")
    await h.emotion.close()
    h.repo.close()


async def _wait_server(server: MockRealtimeServer, etype: str, timeout: float = 5.0) -> None:
    async with asyncio.timeout(timeout):
        while not server.of(etype):
            await asyncio.sleep(0.01)


@pytest.mark.integration
async def test_voice_tool_call_approved_result_returned_and_spoken_same_session(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        session_update = (await _wait_for_update(server))["session"]
        assert [t["name"] for t in session_update["tools"]] == ["tasks_add", "tasks_list"]
        proposed = await h.wait_for("tool.proposed")
        assert proposed["tool_name"] == "tasks.add" and proposed["call_id"] == "call_1"
        requested = await h.wait_for("approval.requested")
        assert await h.repo.count() == 0, "nothing is written before approval"
        h.approve(requested)
        completed = await h.wait_for("tool.completed")
        assert completed["outcome"] == "succeeded"
        assert await h.repo.count() == 1
        await _wait_server(server, "response.create")
        outputs = server.of("conversation.item.create")
        assert len(outputs) == 1
        item = outputs[0]["item"]
        assert item["type"] == "function_call_output" and item["call_id"] == "call_1"
        assert json.loads(item["output"])["ok"] is True
        final = await h.wait_for("transcript.final")
        assert final == {"speaker": "assistant", "text": "Görevi ekledim."}
        async with asyncio.timeout(5):
            while not h.audio_out:
                await asyncio.sleep(0.01)
        assert server.connections == 1, "single upstream session for the whole exchange"
        assert server.auth_headers == [f"Bearer {FAKE_KEY}"]
    finally:
        await _teardown(h)


async def _wait_for_update(server: MockRealtimeServer) -> dict[str, Any]:
    await _wait_server(server, "session.update")
    return server.of("session.update")[0]


@pytest.mark.integration
@pytest.mark.security
async def test_denied_approval_writes_nothing_and_reports_denial(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        requested = await h.wait_for("approval.requested")
        h.approve(requested, decision="deny")
        completed = await h.wait_for("tool.completed")
        assert completed["outcome"] == "denied" and completed["error_code"] == "TOOL_DENIED"
        await _wait_server(server, "conversation.item.create")
        output = json.loads(server.of("conversation.item.create")[0]["item"]["output"])
        assert output["ok"] is False and output["error_code"] == "TOOL_DENIED"
        assert await h.repo.count() == 0
    finally:
        await _teardown(h)


@pytest.mark.integration
@pytest.mark.security
async def test_barge_in_invalidates_pending_approval_and_sends_no_stale_result(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        requested = await h.wait_for("approval.requested")
        await h.session.interrupt()
        resolved = await h.wait_for("approval.resolved")
        assert resolved["status"] == "cancelled"
        # The old approval can no longer be used.
        late = h.gate.resolve(
            approval_id=requested["approval_id"],
            decision="approve",
            params_hash_echo=requested["params_hash"],
            session_id=SESSION,
        )
        assert not late.ok and late.error is ErrorCode.APPROVAL_NOT_PENDING
        await h.wait_for("tool.completed")
        await asyncio.sleep(0.1)
        assert await h.repo.count() == 0
        assert server.of("conversation.item.create") == [], "no result for an interrupted turn"
        assert server.of("response.cancel"), "Gateway cancelled the upstream response"
    finally:
        await _teardown(h)


@pytest.mark.integration
@pytest.mark.security
async def test_duplicate_tool_events_create_one_approval_and_one_task(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    server.tool = ToolScript(duplicate=True)
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        requested = await h.wait_for("approval.requested")
        await asyncio.sleep(0.1)
        assert len(h.of("approval.requested")) == 1
        assert len(h.of("tool.proposed")) == 1
        h.approve(requested)
        await h.wait_for("tool.completed")
        await _wait_server(server, "response.create")
        assert await h.repo.count() == 1
        assert len(server.of("conversation.item.create")) == 1
    finally:
        await _teardown(h)


@pytest.mark.integration
@pytest.mark.security
async def test_provider_disconnect_cancels_pending_approval_without_side_effect(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    server.drop_after_tool = True
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        await h.wait_for("approval.requested")
        resolved = await h.wait_for("approval.resolved")
        assert resolved["status"] == "cancelled"
        await h.wait_for("tool.completed")
        assert await h.repo.count() == 0
        states = [p["state"] for p in h.of("session.state")]
        async with asyncio.timeout(5):
            while "stopped" not in states:
                await asyncio.sleep(0.01)
                states = [p["state"] for p in h.of("session.state")]
        assert h.stopped == 1
        assert server.connections == 1, "no automatic paid reconnect"
    finally:
        await _teardown(h)


@pytest.mark.integration
@pytest.mark.security
async def test_malformed_arguments_are_refused_without_approval(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    server.tool = ToolScript(arguments="{not-json")
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        await _wait_server(server, "conversation.item.create")
        output = json.loads(server.of("conversation.item.create")[0]["item"]["output"])
        assert output == {"ok": False, "error_code": "TOOL_INVALID_ARGUMENTS"}
        assert h.of("approval.requested") == []
        assert await h.repo.count() == 0
    finally:
        await _teardown(h)


@pytest.mark.integration
@pytest.mark.security
async def test_unknown_tool_from_model_is_rejected_by_agent(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    server.tool = ToolScript(name="system_shell_run", arguments='{"cmd": "format C:"}')
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        completed = await h.wait_for("tool.completed")
        assert completed["error_code"] == "TOOL_UNKNOWN"
        assert h.of("approval.requested") == []
    finally:
        await _teardown(h)


@pytest.mark.integration
@pytest.mark.security
async def test_session_isolation_old_call_ids_rejected_in_new_session(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    h = await _make(tmp_path, server)
    await h.speak()
    await h.wait_for("approval.requested")
    await h.session.stop("user_stop")
    assert await h.repo.count() == 0
    # A new session gets a new adapter/provider; the old call id is unknown there.
    server2 = MockRealtimeServer(tool=None)
    await server2.start()
    try:
        (tmp_path / "second").mkdir(exist_ok=True)
        h2 = LiveHarness(tmp_path / "second", server2)
        await h2.session.start()
        await h2.speak()
        await _wait_server(server2, "session.update")
        delivered = await h2.provider.submit_tool_result("call_1", {"ok": True})
        assert delivered is False
        assert server2.of("conversation.item.create") == []
        await _teardown(h2)
    finally:
        await server2.close()
        await h.emotion.close()
        h.repo.close()


@pytest.mark.integration
@pytest.mark.security
async def test_api_key_never_reaches_events_or_logs(
    tmp_path: Path, server: MockRealtimeServer, caplog: pytest.LogCaptureFixture
) -> None:
    configure_logging("DEBUG")
    assert logging.getLogger("websockets.client").getEffectiveLevel() >= logging.WARNING
    caplog.set_level(logging.DEBUG, logger="relay_runtime")
    server.drop_after_tool = True
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        await h.wait_for("approval.requested")
        await asyncio.sleep(0.3)
        assert FAKE_KEY not in json.dumps([e[1] for e in h.events], ensure_ascii=False)
        assert FAKE_KEY not in caplog.text
    finally:
        await _teardown(h)


# ------------------------------------------------------------------ live-cost guards
def _catalog(key: str | None = FAKE_KEY, allow_live: bool = True) -> ProviderCatalog:
    return ProviderCatalog(allow_live=allow_live, get_api_key=lambda: key)


@pytest.mark.security
def test_live_requires_consent_key_and_budget() -> None:
    consent = LiveConsent(notice_version="live-cost-v2", max_duration_s=30)
    assert (
        _catalog(allow_live=False)
        .select(OPENAI_REALTIME_PROVIDER_ID, "gpt-realtime", session_id="s")
        .error
        is ErrorCode.MODEL_UNSUPPORTED
    )
    assert (
        _catalog(key=None)
        .select(OPENAI_REALTIME_PROVIDER_ID, "gpt-realtime", session_id="s", live_consent=consent)
        .error
        is ErrorCode.KEY_MISSING
    )
    catalog = _catalog()
    no_consent = catalog.select(OPENAI_REALTIME_PROVIDER_ID, "gpt-realtime", session_id="s")
    assert no_consent.error is ErrorCode.LIVE_CONSENT_REQUIRED
    stale = LiveConsent(notice_version="live-cost-v0", max_duration_s=30)
    assert (
        catalog.select(
            OPENAI_REALTIME_PROVIDER_ID, "gpt-realtime", session_id="s", live_consent=stale
        ).error
        is ErrorCode.LIVE_CONSENT_REQUIRED
    )
    assert catalog.remaining_live_sessions == 3, "refused selections consume no budget"
    for i in range(3):
        sel = catalog.select(
            OPENAI_GPT_LIVE_PROVIDER_ID, "gpt-live-1", session_id=f"s{i}", live_consent=consent
        )
        assert sel.provider is not None and sel.max_duration_s == 30
    exhausted = catalog.select(
        OPENAI_REALTIME_PROVIDER_ID, "gpt-realtime", session_id="s9", live_consent=consent
    )
    assert exhausted.error is ErrorCode.LIVE_LIMIT_REACHED
    snap = {p["provider_id"]: p for p in catalog.snapshot()["providers"]}
    assert snap[OPENAI_REALTIME_PROVIDER_ID]["unavailable_reason"] == "LIVE_BUDGET_EXHAUSTED"


def test_catalog_pricing_is_source_dated_and_not_guessed() -> None:
    snap = {p["provider_id"]: p for p in _catalog().snapshot()["providers"]}
    realtime = snap[OPENAI_REALTIME_PROVIDER_ID]["pricing"][0]
    assert realtime["estimate_usd_per_minute"] is None, "no token/min ratio is documented"
    assert realtime["retrieved_on"] == "2026-11-23"
    live = snap[OPENAI_GPT_LIVE_PROVIDER_ID]["pricing"][0]
    assert live["estimate_usd_per_minute"] == 0.05
    assert snap["fake-scripted"]["pricing"] is None


@pytest.mark.integration
async def test_live_duration_limit_stops_session_without_retry(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    server.tool = None
    h = LiveHarness(tmp_path, server)
    h.session._max_duration_s = 1  # contract minimum is 15 s; shortened for the test
    await h.session.start()
    try:
        async with asyncio.timeout(5):
            while h.stopped == 0:
                await asyncio.sleep(0.02)
        reasons = [p["reason"] for p in h.of("session.state") if p["state"] == "stopped"]
        assert reasons == ["live_limit_reached"]
        assert server.connections == 1
    finally:
        await _teardown(h)
