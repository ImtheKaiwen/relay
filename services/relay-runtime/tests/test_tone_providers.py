"""Microphone frames -> local estimate -> Gateway -> mock Live / Realtime (WP-05D.5).

The classifier is a stub and the providers are local mocks: this proves the chain, the consent
gates and what crosses the socket. It does not prove how a real model then sounds.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from relay_runtime.contracts.audio_frame import WireAudioFrame
from relay_runtime.emotion import tone
from relay_runtime.emotion.adapters.fake import TEST_MANIFEST
from relay_runtime.emotion.contract import AudioWindow, EmotionMode, ModelManifest, RawInference
from relay_runtime.emotion.engine import CONSENT_VERSION, EmotionEngine, EmotionEvent, ModeRequest
from relay_runtime.voice import session as session_module
from tests.mock_openai import MockRealtimeServer
from tests.test_gateway_live_integration import LiveHarness
from tests.test_wp044_gpt_live_delegation import Harness, MockLive, until

pytestmark = pytest.mark.integration

LABELS = ["angry", "disgust", "fear", "happy", "neutral", "sad", "surprise"]
MANIFEST = ModelManifest.model_validate(
    TEST_MANIFEST.model_dump()
    | {
        "output": TEST_MANIFEST.output.model_dump() | {"labels": LABELS},
        "input": TEST_MANIFEST.input.model_dump() | {"window_ms": 200, "hop_ms": 100},
    }
)


class Stub:
    """Says what the test tells it to; loud audio is speech, anything else silence."""

    label = "sad"

    @property
    def manifest(self) -> ModelManifest:
        return MANIFEST

    async def load(self) -> None:
        return None

    async def infer(self, window: AudioWindow) -> RawInference:
        if not any(window.pcm_mono):
            return RawInference(None, None, "silence")
        return RawInference(self.label, 0.9, "usable")

    async def close(self) -> None:
        return None


class Chain:
    def __init__(self, harness: Any, server: Any) -> None:
        self.harness, self.server = harness, server
        self.engine = EmotionEngine(Stub, self._publish, ui_min_interval_s=0.0)
        harness.session._emotion = self.engine  # pyright: ignore[reportPrivateUsage]
        conditioner = harness.session._conditioner  # pyright: ignore[reportPrivateUsage]
        conditioner._allowed = lambda: (  # pyright: ignore[reportPrivateUsage]
            harness.session.active and self.engine.mode is EmotionMode.ADAPTIVE
        )
        self.observations: list[dict[str, Any]] = []
        self._seq = 0

    async def _publish(self, event: EmotionEvent) -> None:
        if event.observation is not None:
            self.observations.append(event.payload)
            await self.harness.session.on_emotion(event.observation)

    async def mode(self, mode: EmotionMode) -> None:
        result = await self.engine.set_mode(
            ModeRequest(mode, CONSENT_VERSION, True, mode is EmotionMode.ADAPTIVE)
        )
        assert result.ok
        self.engine.bind_session(self.harness.session.session_id, self.harness.session.turn_id)
        await self.harness.session.refresh_guidance()

    async def speak(self, frames: int = 30) -> None:
        payload = b"\x00\x20\x00\xe0" * 160
        for _ in range(frames):
            self._seq += 1
            self.harness.session.push_audio(WireAudioFrame(self._seq, 0, self._seq * 20, payload))
            await asyncio.sleep(0.02)

    def notes(self) -> list[str]:
        """Every style note that crossed the socket."""
        found = []
        for event in self.server.received:
            if event["type"] == "session.instructions.append":
                found.append(event["content"])
            elif event["type"] == "session.update" and str(event.get("event_id", "")).startswith(
                "kg_gdn_"
            ):
                found.append(event["session"]["instructions"])
        return found


@pytest.fixture(params=["gpt-live", "gpt-realtime"])
async def chain(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Chain]:
    monkeypatch.setattr(session_module, "GUIDANCE_QUIET_S", 0.0)
    monkeypatch.setattr(tone, "MIN_CHANGE_INTERVAL_S", 0.0)
    monkeypatch.setattr(tone, "MIN_CLEAR_INTERVAL_S", 0.0)
    if request.param == "gpt-live":
        server: Any = MockLive()
        await server.start()
        harness: Any = Harness(tmp_path, server)
    else:
        server = MockRealtimeServer(tool=None)
        await server.start()
        harness = LiveHarness(tmp_path, server)
    await harness.session.start()
    await until(lambda: any(p["state"] == "ready" for p in harness.of("session.state")))
    built = Chain(harness, server)
    yield built
    await harness.session.stop("test_teardown")
    await built.engine.close()
    await harness.emotion.close()
    harness.repo.close()
    await server.close()


async def test_speech_reaches_the_provider_as_one_fixed_note(chain: Chain) -> None:
    await chain.mode(EmotionMode.ADAPTIVE)
    await chain.speak()
    await until(lambda: bool(chain.notes()))
    await asyncio.sleep(0.2)
    notes = chain.notes()
    assert len(notes) == 1 and notes[0].endswith(tone.GUIDANCE["supportive"])
    assert "0.9" not in notes[0] and "sad" not in notes[0], "no score and no label is sent"
    assert chain.harness.of("emotion.guidance")[-1] == {"state": "applied", "tone": "supportive"}
    assert chain.harness.session.summary()["style_notes_sent"] == 1
    assert chain.harness.session.active


@pytest.mark.security
async def test_visual_only_sends_nothing(chain: Chain) -> None:
    await chain.mode(EmotionMode.VISUAL_ONLY)
    await chain.speak()
    assert chain.observations, "the local estimate is still produced"
    assert chain.notes() == []
    assert chain.harness.session.summary()["style_notes_sent"] == 0


@pytest.mark.security
async def test_revoking_sharing_withdraws_the_note_and_stops(chain: Chain) -> None:
    await chain.mode(EmotionMode.ADAPTIVE)
    await chain.speak()
    await until(lambda: len(chain.notes()) == 1)
    await chain.mode(EmotionMode.VISUAL_ONLY)
    await until(lambda: len(chain.notes()) == 2)
    assert tone.GUIDANCE["supportive"] not in chain.notes()[1]
    await chain.speak()
    assert len(chain.notes()) == 2


async def test_silence_sends_nothing(chain: Chain) -> None:
    await chain.mode(EmotionMode.ADAPTIVE)
    for index in range(30):
        chain.harness.session.push_audio(WireAudioFrame(index + 1, 0, index * 20, bytes(640)))
        await asyncio.sleep(0.02)
    assert chain.notes() == []
    assert all(o["emotion"] == "neutral" for o in chain.observations)
