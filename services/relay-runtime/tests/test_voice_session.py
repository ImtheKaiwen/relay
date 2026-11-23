"""Vertical slice with the fake provider (PRD gate K1, T-007/T-008).

Real components: kaiwen-gateway ``VoiceBridgeSession`` (media), kaiwen-agent
``ToolExecutor`` (policy/approval/idempotency), SQLite repository, Relay gate.
Fake component: the scripted provider (no ASR, no network, no API key).
"""

from __future__ import annotations

import asyncio
import struct
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from relay_runtime.agent.tool_runtime import RelayToolRuntime
from relay_runtime.approvals.gate import ApprovalEvent, InteractiveApprovalGate
from relay_runtime.contracts.audio_frame import WireAudioFrame
from relay_runtime.emotion.adapters.fake import FakeEmotionAdapter
from relay_runtime.emotion.engine import EmotionEngine, EmotionEvent
from relay_runtime.observability.metrics import RuntimeMetrics
from relay_runtime.providers.fake import FakeScriptedProvider
from relay_runtime.storage.tasks_repository import TasksRepository
from relay_runtime.voice.session import LiveSession


class Harness:
    def __init__(self, tmp_path: Path, ttl: float = 5.0) -> None:
        self.events: list[tuple[str, dict[str, Any], int | None]] = []
        self.audio_out: list[WireAudioFrame] = []
        self.repo = TasksRepository(tmp_path / "t.db")
        self.metrics = RuntimeMetrics()
        self.gate = InteractiveApprovalGate(self._on_approval, ttl_seconds=ttl)
        self.tools = RelayToolRuntime(repository=self.repo, approval_gate=self.gate)
        self.emotion_events: list[EmotionEvent] = []
        self.emotion_adapter = FakeEmotionAdapter()
        self.emotion = EmotionEngine(
            lambda: self.emotion_adapter, self._on_emotion, source="test_fake_adapter"
        )
        self.provider = FakeScriptedProvider()
        self.session = LiveSession(
            session_id="ses-test",
            provider=self.provider,
            tool_runtime=self.tools,
            approval_gate=self.gate,
            emotion=self.emotion,
            emit=self._emit,
            send_audio=self.audio_out.append,
            clear_audio=lambda: 0,
            metrics=self.metrics,
        )

    async def _emit(self, kind: str, payload: dict[str, Any], turn: int | None) -> None:
        self.events.append((kind, payload, turn))

    async def _on_approval(self, event: ApprovalEvent) -> None:
        self.events.append((event.kind, event.payload, event.turn_id))

    async def _on_emotion(self, event: EmotionEvent) -> None:
        self.emotion_events.append(event)

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [payload for k, payload, _ in self.events if k == kind]

    async def wait_for(self, kind: str, count: int = 1, timeout: float = 2.0) -> dict[str, Any]:
        deadline = asyncio.get_running_loop().time() + timeout
        while len(self.of(kind)) < count:
            if asyncio.get_running_loop().time() > deadline:
                raise AssertionError(f"timeout waiting for {kind}: {[k for k, *_ in self.events]}")
            await asyncio.sleep(0.005)
        return self.of(kind)[count - 1]


@pytest.fixture
async def harness(tmp_path: Path) -> AsyncIterator[Harness]:
    h = Harness(tmp_path)
    await h.session.start()
    yield h
    await h.session.stop("test_teardown")
    await h.emotion.close()
    h.repo.close()


def mic_frame(seq: int, amplitude: int = 8000) -> WireAudioFrame:
    payload = struct.pack("<320h", *([amplitude, -amplitude] * 160))
    return WireAudioFrame(sequence=seq, turn_id=0, timestamp_ms=seq * 20, payload=payload)


async def test_audio_flows_through_gateway_bridge(harness: Harness) -> None:
    for seq in range(10):
        harness.session.push_audio(mic_frame(seq))
    for _ in range(200):
        if harness.provider.media.frames_received >= 10:
            break
        await asyncio.sleep(0.005)
    assert harness.provider.media.frames_received == 10
    assert harness.session.bridge.inbound_frames_transferred == 10


async def test_tool_call_approved_then_spoken_in_same_session(harness: Harness) -> None:
    assert (await harness.session.input_text("görev ekle: Renault sunumunu hazırla")) is None
    proposed = await harness.wait_for("tool.proposed")
    assert proposed["tool_name"] == "tasks.add"
    requested = await harness.wait_for("approval.requested")
    assert await harness.repo.count() == 0
    harness.gate.resolve(
        approval_id=requested["approval_id"],
        decision="approve",
        params_hash_echo=requested["params_hash"],
        session_id="ses-test",
    )
    completed = await harness.wait_for("tool.completed")
    assert completed["outcome"] == "succeeded"
    final = await harness.wait_for("transcript.final", count=2)  # user + assistant
    assert final == {"speaker": "assistant", "text": "Görev eklendi: Renault sunumunu hazırla"}
    for _ in range(200):
        if len(harness.audio_out) >= 10:
            break
        await asyncio.sleep(0.005)
    assert len(harness.audio_out) >= 10, "assistant audio came back through the Gateway bridge"
    assert await harness.repo.count() == 1


@pytest.mark.security
async def test_denied_tool_call_has_no_side_effect_and_is_reported(harness: Harness) -> None:
    await harness.session.input_text("ekle: Gizli görev")
    requested = await harness.wait_for("approval.requested")
    harness.gate.resolve(
        approval_id=requested["approval_id"],
        decision="deny",
        params_hash_echo=requested["params_hash"],
        session_id="ses-test",
    )
    completed = await harness.wait_for("tool.completed")
    assert completed["outcome"] == "denied"
    assert completed["error_code"] == "TOOL_DENIED"
    final = await harness.wait_for("transcript.final", count=2)
    assert "hiçbir değişiklik yapılmadı" in final["text"]
    assert await harness.repo.count() == 0


@pytest.mark.security
async def test_hallucinated_shell_tool_never_runs(harness: Harness) -> None:
    await harness.session.input_text("komut çalıştır: format C:")
    completed = await harness.wait_for("tool.completed")
    assert completed["tool_name"] == "system.shell.run"
    assert completed["error_code"] == "TOOL_UNKNOWN"
    assert harness.of("approval.requested") == []


async def test_barge_in_cancels_pending_approval_and_advances_turn(harness: Harness) -> None:
    await harness.session.input_text("ekle: Kesilecek görev")
    await harness.wait_for("approval.requested")
    turn_before = harness.session.turn_id
    outcome = await harness.session.interrupt()
    assert outcome["new_turn_id"] == turn_before + 1
    assert outcome["approvals_cancelled"] == 1
    completed = await harness.wait_for("tool.completed")
    assert completed["outcome"] == "denied"
    assert await harness.repo.count() == 0
    assert harness.metrics.interruption.summary().available


async def test_stop_cancels_pending_approval(harness: Harness) -> None:
    await harness.session.input_text("ekle: Yarım kalan")
    await harness.wait_for("approval.requested")
    await harness.session.stop("user_stop")
    resolved = await harness.wait_for("approval.resolved")
    assert resolved["status"] == "cancelled"
    assert await harness.repo.count() == 0
    states = [p["state"] for p in harness.of("session.state")]
    assert states[-2:] == ["stopping", "stopped"]


@pytest.mark.security
async def test_emotion_off_means_zero_inference_during_voice(harness: Harness) -> None:
    for seq in range(200):  # 4 s of audio
        harness.session.push_audio(mic_frame(seq))
    await asyncio.sleep(0.1)
    assert harness.emotion_adapter.calls == 0
    assert harness.emotion.windows_submitted == 0
    assert [e for e in harness.emotion_events if e.kind == "emotion.observation"] == []
    assert harness.metrics.outbound_emotion_context == 0
