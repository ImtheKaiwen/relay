"""WP-04: audio/turn/lifecycle flows through the REAL Gateway adapter and Agent, mock OpenAI server.

Real: Gateway ``OpenAIRealtimeMediaAdapter`` (WebSocket client, resampling), VoiceBridgeSession,
LiveSession, DesktopMediaPort, Agent tool executor + approval gate, SQLite, SerV5Adapter protocol
(synthetic stub worker). Mock: only the OpenAI server (loopback). Nothing here is a real microphone
or speaker test and nothing reaches the real OpenAI.
"""

from __future__ import annotations

import asyncio
import base64
import struct
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from relay_runtime.contracts.audio_frame import WireAudioFrame
from relay_runtime.emotion.adapters.ser_v5 import SerV5Adapter
from relay_runtime.emotion.contract import AudioWindow, EmotionMode, ModelState
from relay_runtime.emotion.engine import CONSENT_VERSION, EmotionEngine, EmotionEvent, ModeRequest
from tests.mock_openai import MockRealtimeServer, ToolScript
from tests.test_gateway_live_integration import LiveHarness

pytestmark = pytest.mark.integration

STUB = str(Path(__file__).parent / "fixtures" / "stub_ser_worker.py")
VISUAL = ModeRequest(EmotionMode.VISUAL_ONLY, CONSENT_VERSION, True, False)


def frame(seq: int, amplitude: int = 6000) -> WireAudioFrame:
    payload = struct.pack("<320h", *([amplitude, -amplitude] * 160))
    return WireAudioFrame(sequence=seq, turn_id=0, timestamp_ms=seq * 20, payload=payload)


async def until(predicate, timeout: float = 5.0) -> None:  # type: ignore[no-untyped-def]
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.005)


def appended(server: MockRealtimeServer) -> int:
    return len([e for e in server.received if e["type"] == "input_audio_buffer.append"])


@pytest.fixture
async def server() -> object:
    srv = MockRealtimeServer(tool=None)
    await srv.start()
    yield srv
    await srv.close()


async def _open(tmp_path: Path, server: MockRealtimeServer, **kwargs) -> LiveHarness:  # type: ignore[no-untyped-def]
    h = LiveHarness(tmp_path, server, **kwargs)
    await h.session.start()
    await until(lambda: bool(server.of("session.update")))
    return h


async def _close(h: LiveHarness) -> None:
    await h.session.stop("test")
    await h.emotion.close()
    h.repo.close()


async def test_two_consecutive_turns_get_distinct_turn_ids_and_audio_per_turn(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    h = await _open(tmp_path, server)
    try:
        for i in range(3):
            h.session.push_audio(frame(i))
        await until(lambda: appended(server) >= 3)  # the provider has really heard the user
        await server.respond("resp_a", done=False)  # assistant is still speaking: a real barge-in
        await until(lambda: len(h.audio_out) >= 3)
        first_turn = {f.turn_id for f in h.audio_out}
        assert len(first_turn) == 1
        await h.session.interrupt()
        await until(lambda: bool(server.of("response.cancel")))
        await until(lambda: server.active_response is None)  # provider acknowledged the cancel
        before = len(h.audio_out)
        heard = appended(server)
        for i in range(3, 6):
            h.session.push_audio(frame(i))
        await until(lambda: appended(server) >= heard + 3)  # new turn's speech reached the provider
        await server.respond("resp_b")
        await until(lambda: len(h.audio_out) >= before + 3)
        new_frames = h.audio_out[before:]
        second_turn = {f.turn_id for f in new_frames}
        assert second_turn and second_turn.isdisjoint(first_turn)
        assert min(second_turn) > max(first_turn)
        assert len(server.of("response.cancel")) >= 1
    finally:
        await _close(h)


async def test_late_audio_of_an_interrupted_response_never_reaches_the_new_turn(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    h = await _open(tmp_path, server)
    try:
        h.session.push_audio(frame(0))
        await until(lambda: appended(server) >= 1)
        await server.respond("resp_old", frames=2)
        await until(lambda: len(h.audio_out) >= 2)
        await h.session.interrupt()
        current = h.session.turn_id
        count = len(h.audio_out)
        await server.push_audio_delta("resp_old")  # provider keeps streaming the cancelled response
        await asyncio.sleep(0.2)
        late = h.audio_out[count:]
        # Either dropped by the Gateway fence or tagged with an older turn the UI discards.
        assert all(f.turn_id < current for f in late), [f.turn_id for f in late]
    finally:
        await _close(h)


async def test_stop_clears_pending_output_and_a_new_session_starts_clean(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    h = await _open(tmp_path, server)
    cleared: list[int] = []
    h.session.port._clear_ui_output = lambda: cleared.append(1) or 0
    try:
        h.session.push_audio(frame(0))
        await until(lambda: appended(server) >= 1)
        await server.respond("resp_a")
        await until(lambda: len(h.audio_out) >= 3)
        await h.session.stop("user")
        assert h.session.port.is_closed
        before = len(h.audio_out)
        await server.push_audio_delta("resp_a")  # arrives after the session ended
        await asyncio.sleep(0.15)
        assert len(h.audio_out) == before
    finally:
        await h.emotion.close()
        h.repo.close()
    fresh_server = MockRealtimeServer(tool=None)
    await fresh_server.start()
    (tmp_path / "second").mkdir()
    second = await _open(tmp_path / "second", fresh_server)
    try:
        assert second.audio_out == [], "nothing from the previous session is carried over"
    finally:
        await _close(second)
        await fresh_server.close()


async def test_provider_disconnect_stops_session_without_automatic_reconnect(
    tmp_path: Path,
) -> None:
    srv = MockRealtimeServer(tool=ToolScript(), drop_after_tool=True)
    await srv.start()
    h = await _open(tmp_path, srv)
    try:
        h.session.push_audio(frame(0))
        async with asyncio.timeout(5):
            while h.stopped == 0:
                await asyncio.sleep(0.02)
        await asyncio.sleep(0.3)
        assert srv.connections == 1, "no automatic (paid) reconnect"
        assert h.of("error.public"), "the UI is told the provider became unavailable"
        late = len(h.audio_out)
        await srv.push_audio_delta("resp_x")
        await asyncio.sleep(0.1)
        assert len(h.audio_out) == late
    finally:
        await _close(h)
        await srv.close()


async def test_microphone_frames_reach_gateway_provider_without_loss_or_reordering(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    h = await _open(tmp_path, server)
    try:
        before = len(server.received)
        total = 100
        for i in range(total):
            h.session.push_audio(frame(i, amplitude=1000 + i))
            await asyncio.sleep(0.001)
        await until(
            lambda: (
                len(
                    [
                        e
                        for e in server.received[before:]
                        if e["type"] == "input_audio_buffer.append"
                    ]
                )
                >= total
            )
        )
        appends = [e for e in server.received[before:] if e["type"] == "input_audio_buffer.append"]
        assert len(appends) == total
        # 16 kHz -> provider rate: 20 ms per frame; order is preserved (amplitude ramps up).
        first = struct.unpack("<h", base64.b64decode(appends[0]["audio"])[:2])[0]
        last = struct.unpack("<h", base64.b64decode(appends[-1]["audio"])[:2])[0]
        assert last > first
        assert h.metrics.inbound_audio_dropped == 0
    finally:
        await _close(h)


# --------------------------------------------------------------------------- emotion fan-out
class RecordingAdapter(SerV5Adapter):
    """Real adapter + stub worker; records the exact audio windows the engine was handed."""

    windows: list[AudioWindow]

    def __init__(self) -> None:
        super().__init__(Path("."), worker_argv=[sys.executable, STUB, "ok"], verify=False)
        self.windows = []

    async def infer(self, window: AudioWindow):  # type: ignore[no-untyped-def]
        self.windows.append(window)
        return await super().infer(window)


async def _emotion_harness(
    tmp_path: Path, server: MockRealtimeServer, adapter: SerV5Adapter, **limits: Any
) -> tuple[LiveHarness, EmotionEngine]:
    async def sink(_: EmotionEvent) -> None:
        return None

    engine = EmotionEngine(lambda: adapter, sink, source="local_emotion_model", **limits)
    h = LiveHarness(tmp_path, server, emotion=engine)
    await h.session.start()
    await until(lambda: bool(server.of("session.update")))
    await engine.set_mode(VISUAL)
    assert engine.model_state is ModelState.READY
    return h, engine


async def test_single_stream_emotion_windows_are_exact_slices_of_what_gateway_received(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    adapter = RecordingAdapter()
    h, engine = await _emotion_harness(tmp_path, server, adapter, ui_min_interval_s=0.0)
    try:
        pushed = bytearray()
        for i in range(250):  # 5 s of 20 ms frames
            f = frame(i, amplitude=500 + (i % 50) * 100)
            pushed.extend(f.payload)
            h.session.push_audio(f)
            await asyncio.sleep(0.002)
        await until(lambda: len(adapter.windows) >= 1, timeout=10)
        first = adapter.windows[0]
        assert len(first.pcm_mono) == 3 * 16000 * 2  # model window: 3 s of 16 kHz PCM16
        assert bytes(pushed).startswith(first.pcm_mono[:2000])
        # Every window is a contiguous slice of the single stream that also went to the Gateway.
        for w in adapter.windows:
            assert w.pcm_mono in bytes(pushed)
        await until(
            lambda: (
                len([e for e in server.received if e["type"] == "input_audio_buffer.append"]) >= 250
            )
        )
        appended = [e for e in server.received if e["type"] == "input_audio_buffer.append"]
        assert len(appended) == 250
        assert h.session.port.inbound_accepted == 250  # one capture stream, not two
    finally:
        await _close(h)
        await engine.close()


async def test_hanging_emotion_worker_never_delays_or_drops_voice_frames(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    adapter = SerV5Adapter(
        Path("."), worker_argv=[sys.executable, STUB, "hang_forever"], verify=False
    )
    h, engine = await _emotion_harness(
        tmp_path, server, adapter, inference_timeout_s=0.2, max_consecutive_failures=2
    )
    try:
        before = len(server.received)
        worst = 0.0
        for i in range(300):  # 6 s
            t0 = time.perf_counter()
            h.session.push_audio(frame(i))
            worst = max(worst, time.perf_counter() - t0)
            await asyncio.sleep(0.003)
        await until(
            lambda: (
                len(
                    [
                        e
                        for e in server.received[before:]
                        if e["type"] == "input_audio_buffer.append"
                    ]
                )
                >= 300
            ),
            timeout=10,
        )
        assert worst < 0.05, "push_audio never waits for emotion"
        assert h.metrics.inbound_audio_dropped == 0
        await until(lambda: engine.model_state is ModelState.ERROR, timeout=10)
        assert h.session.port.is_closed is False  # the voice session is still alive
    finally:
        await _close(h)
        await engine.close()


async def test_closing_the_session_while_emotion_is_busy_releases_the_worker(
    tmp_path: Path, server: MockRealtimeServer
) -> None:
    adapter = SerV5Adapter(Path("."), worker_argv=[sys.executable, STUB, "slow_on_2"], verify=False)
    h, engine = await _emotion_harness(tmp_path, server, adapter)
    try:
        for i in range(200):
            h.session.push_audio(frame(i))
            await asyncio.sleep(0.002)
    finally:
        await h.session.stop("test")
        await engine.close()
        h.repo.close()
    proc = adapter._proc
    assert proc is None or proc.returncode is not None, "worker process is gone"
