"""WP-04.2: Agent readiness and transcript regression (REAL Gateway adapter, mock OpenAI).

Nothing here changes the working transcript/playback path; it pins it. No network, no key, no cost.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from kaiwen_gateway.modules.voice.semantic import TranscriptEvent

from tests.mock_openai import MockRealtimeServer, ToolScript
from tests.test_gateway_live_integration import LiveHarness, mic_frame

pytestmark = pytest.mark.integration


async def _until(predicate, timeout: float = 5.0) -> None:  # type: ignore[no-untyped-def]
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.005)


async def test_tasks_list_goes_through_the_gateway_needs_no_approval_and_is_spoken(
    tmp_path: Path,
) -> None:
    server = MockRealtimeServer(
        tool=ToolScript(call_id="call_list", name="tasks_list", arguments="{}")
    )
    await server.start()
    h = LiveHarness(tmp_path, server)
    await h.session.start()
    try:
        await _until(lambda: bool(server.of("session.update")))
        await h.speak()
        completed = await h.wait_for("tool.completed")
        assert completed["tool_name"] == "tasks.list"
        assert h.of("approval.requested") == [], "read-only listing never asks for approval"
        await _until(lambda: bool(server.of("conversation.item.create")))
        item = server.of("conversation.item.create")[0]["item"]
        assert item["type"] == "function_call_output" and item["call_id"] == "call_list"
        assert json.loads(item["output"])["ok"] is True
        await _until(lambda: bool(h.audio_out))  # the continuation is spoken in the same session
        assert server.connections == 1
    finally:
        await h.session.stop("test")
        await h.emotion.close()
        h.repo.close()
        await server.close()
        await server.close()


async def test_assistant_transcript_still_reaches_the_ui_events(tmp_path: Path) -> None:
    server = MockRealtimeServer(tool=None)
    await server.start()
    h = LiveHarness(tmp_path, server)
    await h.session.start()
    try:
        await _until(lambda: bool(server.of("session.update")))
        h.session.push_audio(mic_frame(0))
        await _until(lambda: bool(server.of("input_audio_buffer.append")))
        await server.send_event({"type": "response.created", "response": {"id": "r1"}})
        await server.send_event(
            {
                "type": "response.output_audio_transcript.delta",
                "response_id": "r1",
                "item_id": "a1",
                "delta": "Sesin geliyor,",
            }
        )
        await server.send_event(
            {
                "type": "response.output_audio_transcript.done",
                "response_id": "r1",
                "item_id": "a1",
                "transcript": "Sesin geliyor, net duyuyorum.",
            }
        )
        await server.send_event(
            {"type": "response.done", "response": {"id": "r1", "status": "completed"}}
        )
        await _until(lambda: any(p["speaker"] == "assistant" for p in h.of("transcript.final")))
        finals = h.of("transcript.final")
        assistant = [p for p in finals if p["speaker"] == "assistant"]
        assert assistant[-1]["text"] == "Sesin geliyor, net duyuyorum."
        assert h.of("transcript.delta"), "streaming deltas still flow"
    finally:
        await h.session.stop("test")
        await h.emotion.close()
        h.repo.close()
        await server.close()
        await server.close()


async def test_user_transcripts_from_the_gateway_keep_their_speaker_and_text(
    tmp_path: Path,
) -> None:
    """GPT-Live delivers the user's words as TranscriptEvent(role="user"); Relay must pass them on.

    (Realtime input transcription stays OFF in Relay: it would be an extra paid model. GPT-Live
    includes both transcripts, which is the path the working live test used.)
    """
    server = MockRealtimeServer(tool=None)
    await server.start()
    h = LiveHarness(tmp_path, server)
    try:
        delta = await h.provider._map(
            TranscriptEvent(sequence=1, turn_id=1, role="user", text="Test bir", is_final=False)
        )
        final = await h.provider._map(
            TranscriptEvent(
                sequence=2, turn_id=1, role="user", text="Test bir iki üç", is_final=True
            )
        )
        assert (delta.speaker, delta.text_delta) == ("user", "Test bir")  # type: ignore[union-attr]
        assert (final.speaker, final.text) == ("user", "Test bir iki üç")  # type: ignore[union-attr]
    finally:
        await h.emotion.close()
        h.repo.close()
        await server.close()
