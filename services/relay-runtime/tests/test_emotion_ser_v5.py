"""SER v5 adapter: integrity gate, worker isolation (stub, CI) and real-model checks (local).

CI never has the model: tests not marked ``real_model`` use ``tests/fixtures/stub_ser_worker.py``,
which speaks the worker wire protocol but contains no model.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import shutil
import struct
import sys
import time
import wave
from pathlib import Path

import pytest

from relay_runtime.emotion.adapters.ser_v5 import (
    HOP_MS,
    LABELS,
    SerV5Adapter,
    _worker_env,
    build_manifest,
    load_reviewed,
    verify_model_dir,
    worker_python,
)
from relay_runtime.emotion.contract import AudioWindow, EmotionMode, ModelState
from relay_runtime.emotion.engine import CONSENT_VERSION, EmotionEngine, EmotionEvent, ModeRequest
from relay_runtime.emotion.inference import EmotionModelUnavailableError

STUB = str(Path(__file__).parent / "fixtures" / "stub_ser_worker.py")
MODEL_DIR = os.environ.get("RELAY_EMOTION_MODEL_DIR")
real_model = pytest.mark.skipif(
    not MODEL_DIR or not Path(MODEL_DIR).is_dir(), reason="local SER model folder not available"
)
VISUAL = ModeRequest(EmotionMode.VISUAL_ONLY, CONSENT_VERSION, True, False)
OFF = ModeRequest(EmotionMode.OFF, CONSENT_VERSION, False, False)
SR = 16000


def pcm(ms: int, amplitude: int = 8000) -> bytes:
    count = SR * ms // 1000
    return struct.pack(f"<{count}h", *([amplitude, -amplitude] * (count // 2)))


def win(index: int, amplitude: int = 8000, session: str = "s1") -> AudioWindow:
    start = index * HOP_MS
    return AudioWindow(session, 1, start, start + 3000, pcm(3000, amplitude))


def stub_adapter(mode: str = "ok") -> SerV5Adapter:
    return SerV5Adapter(Path("."), worker_argv=[sys.executable, STUB, mode], verify=False)


class Sink:
    def __init__(self) -> None:
        self.events: list[EmotionEvent] = []

    async def __call__(self, event: EmotionEvent) -> None:
        self.events.append(event)


# --- manifest / integrity
def test_manifest_is_valid_and_release_gate_stays_closed() -> None:
    manifest = build_manifest()
    assert manifest.input.sample_rate_hz == 16000 and manifest.input.window_ms == 3000
    assert manifest.output.labels == list(LABELS)
    assert manifest.output.score_semantics == "softmax"
    assert manifest.output.calibration_version is None  # uncalibrated: never shown as a percentage
    assert manifest.release_ready is False  # rights: redistribution NOT approved


def test_reviewed_list_covers_runtime_files_only_with_hashes() -> None:
    reviewed = load_reviewed()
    assert "models/model_emb_int8.onnx" in reviewed and "models/silero_vad.onnx" in reviewed
    assert all(len(v["sha256"]) == 64 for v in reviewed.values())
    assert not any(k.endswith((".wav", ".md")) for k in reviewed)


def test_missing_dir_and_missing_file_are_refused(tmp_path: Path) -> None:
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_DIR_MISSING"):
        verify_model_dir(tmp_path / "nope")
    reviewed = {"a.npz": {"bytes": 1, "sha256": "0" * 64}}
    root = tmp_path / "m"
    root.mkdir()
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_FILE_MISSING"):
        verify_model_dir(root, reviewed)


def test_tampered_file_and_unknown_code_are_refused(tmp_path: Path) -> None:
    reviewed = {"a.npz": {"bytes": 1, "sha256": hashlib.sha256(b"x").hexdigest()}}
    root = tmp_path / "m"
    root.mkdir()
    (root / "a.npz").write_bytes(b"x")
    assert verify_model_dir(root, reviewed) == root.resolve()
    (root / "a.npz").write_bytes(b"y")
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_INTEGRITY_FAILED"):
        verify_model_dir(root, reviewed)
    (root / "a.npz").write_bytes(b"x")
    (root / "evil.py").write_text("import os")
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_UNEXPECTED_CODE"):
        verify_model_dir(root, reviewed)
    (root / "evil.py").unlink()
    (root / "helper.dll").write_bytes(b"MZ")
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_UNEXPECTED_CODE"):
        verify_model_dir(root, reviewed)


def test_pycache_and_symlink_are_refused(tmp_path: Path) -> None:
    reviewed: dict[str, dict[str, object]] = {}
    root = tmp_path / "m"
    (root / "__pycache__").mkdir(parents=True)
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_UNEXPECTED_FILE"):
        verify_model_dir(root, reviewed)
    shutil.rmtree(root / "__pycache__")
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    try:
        (root / "link.txt").symlink_to(outside)
    except OSError:
        pytest.skip("symlinks need privileges on this machine")
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_SYMLINK_REFUSED"):
        verify_model_dir(root, reviewed)


# --- worker protocol (stub)
async def test_stub_roundtrip_gap_flag_and_silence() -> None:
    adapter = stub_adapter()
    await adapter.load()
    try:
        first = await adapter.infer(win(0))
        assert (first.label, first.quality) == ("neutral", "usable")
        quiet = await adapter.infer(win(1, amplitude=0))
        assert quiet.label is None and quiet.quality == "silence"
    finally:
        await adapter.close()


async def test_bad_worker_labels_are_refused() -> None:
    adapter = SerV5Adapter(
        Path("."),
        worker_argv=[
            sys.executable,
            "-c",
            "import sys;"
            'sys.stdout.write(\'{"type":"ready","labels":["a","b"]}\\n\');sys.stdout.flush();'
            "sys.stdin.read()",
        ],
        verify=False,
    )
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_LABELS_MISMATCH"):
        await adapter.load()


async def test_fatal_worker_reports_code_not_path() -> None:
    adapter = SerV5Adapter(
        Path("."),
        worker_argv=[
            sys.executable,
            "-c",
            "import sys;"
            'sys.stdout.write(\'{"type":"fatal","code":"MODEL_LOAD_FAILED"}\\n\');sys.stdout.flush()',
        ],
        verify=False,
    )
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_LOAD_FAILED"):
        await adapter.load()


async def test_worker_crash_degrades_emotion_only_and_restarts_once() -> None:
    adapter = stub_adapter("crash_on_2")
    await adapter.load()
    try:
        await adapter.infer(win(0))
        with pytest.raises(EmotionModelUnavailableError):
            await adapter.infer(win(1))  # worker exits mid-request
        again = await adapter.infer(win(2))  # supervised restart
        assert again.quality == "usable"
    finally:
        await adapter.close()


async def test_engine_survives_worker_crash_and_garbage_replies() -> None:
    sink = Sink()
    engine = EmotionEngine(
        lambda: stub_adapter("garbage"), sink, source="local_emotion_model", ui_min_interval_s=0.0
    )
    await engine.set_mode(VISUAL)
    assert engine.model_state is ModelState.READY
    engine.bind_session("s1", 1)
    for i in range(6):
        engine.submit(win(i))
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.3)
    # a bad reply degrades emotion, never raises into the caller; observations still flow afterwards
    assert engine.model_state in {ModelState.READY, ModelState.DEGRADED}
    await engine.close()


async def test_inference_timeout_does_not_block_submit_and_queue_stays_bounded() -> None:
    sink = Sink()
    engine = EmotionEngine(
        lambda: stub_adapter("hang_forever"),
        sink,
        source="local_emotion_model",
        inference_timeout_s=0.2,
        max_consecutive_failures=2,
    )
    await engine.set_mode(VISUAL)
    engine.bind_session("s1", 1)
    started = time.perf_counter()
    for i in range(200):
        engine.submit(win(i % 4))
    assert (time.perf_counter() - started) < 0.5  # submit is non-blocking
    assert engine.queue_depth <= 2  # bounded, drop-oldest
    await asyncio.sleep(0.8)
    assert engine.model_state is ModelState.ERROR  # emotion errored; no exception escaped
    await engine.close()


async def test_off_mode_never_spawns_a_worker() -> None:
    created: list[SerV5Adapter] = []

    def factory() -> SerV5Adapter:
        adapter = stub_adapter()
        created.append(adapter)
        return adapter

    engine = EmotionEngine(factory, Sink(), source="local_emotion_model")
    engine.bind_session("s1", 1)
    assert engine.submit(win(0)) is False
    assert created == [] and engine.model_state is ModelState.OFF
    await engine.close()


async def test_adaptive_stays_blocked_with_a_real_adapter() -> None:
    engine = EmotionEngine(lambda: stub_adapter(), Sink(), source="local_emotion_model")
    result = await engine.set_mode(ModeRequest(EmotionMode.ADAPTIVE, CONSENT_VERSION, True, True))
    assert result.ok is False and engine.mode is EmotionMode.OFF
    await engine.close()


def test_worker_environment_has_no_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("RELAY_SECRET_TEST", "x")
    env = _worker_env()
    assert "OPENAI_API_KEY" not in env and "RELAY_SECRET_TEST" not in env


# --- real model (local only)
def _read_wav(path: Path) -> bytes:
    with wave.open(str(path)) as handle:
        assert (handle.getframerate(), handle.getnchannels(), handle.getsampwidth()) == (
            16000,
            1,
            2,
        )
        return handle.readframes(handle.getnframes())


@real_model
def test_real_model_dir_passes_integrity_gate() -> None:
    assert MODEL_DIR is not None
    verify_model_dir(Path(MODEL_DIR))


@real_model
async def test_real_model_loads_and_labels_are_in_the_manifest() -> None:
    assert MODEL_DIR is not None
    adapter = SerV5Adapter(Path(MODEL_DIR))
    await adapter.load()
    try:
        assert adapter.load_ms is not None
        raw = _read_wav(Path(MODEL_DIR) / "ser/demo/samples/en_calm_then_angry_car.wav")
        labels: set[str] = set()
        usable = 0
        step = HOP_MS * SR * 2 // 1000
        window_bytes = 3 * SR * 2
        for index, offset in enumerate(range(0, len(raw) - window_bytes, step)):
            result = await adapter.infer(
                AudioWindow(
                    "s1",
                    1,
                    index * HOP_MS,
                    index * HOP_MS + 3000,
                    raw[offset : offset + window_bytes],
                )
            )
            if result.label:
                labels.add(result.label)
                usable += 1
                assert result.score is not None and 0.0 <= result.score <= 1.0
        assert usable > 0 and labels <= set(LABELS)
    finally:
        await adapter.close()


@real_model
async def test_real_model_silence_is_not_an_emotion() -> None:
    assert MODEL_DIR is not None
    adapter = SerV5Adapter(Path(MODEL_DIR))
    await adapter.load()
    try:
        for i in range(4):
            result = await adapter.infer(win(i, amplitude=0))
            assert result.label is None and result.quality in {"silence", "out_of_domain"}
    finally:
        await adapter.close()


async def test_hop_stride_is_sent_to_the_worker_and_validated() -> None:
    """The worker must know how many NEW samples a contiguous window carries (flags >> 8)."""
    echo = (
        "import struct,sys,json\n"
        "H=struct.Struct('<4sIII')\n"
        "print(json.dumps({'type':'ready','labels':['angry','disgust','fear','happy','neutral',"
        "'sad','surprise'],'load_ms':1}),flush=True)\n"
        "i=sys.stdin.buffer\n"
        "while True:\n"
        " h=i.read(H.size)\n"
        " if len(h)<H.size: break\n"
        " _,rid,n,f=H.unpack(h); i.read(n*2)\n"
        " print(json.dumps({'id':rid,'ok':True,'label':'neutral','score':(f>>8)/100000,"
        "'quality':'usable'}),flush=True)\n"
    )
    adapter = SerV5Adapter(
        Path("."), hop_ms=1000, worker_argv=[sys.executable, "-c", echo], verify=False
    )
    assert adapter.manifest.input.hop_ms == 1000
    await adapter.load()
    try:
        first = await adapter.infer(AudioWindow("s", 1, 0, 3000, pcm(3000)))
        second = await adapter.infer(AudioWindow("s", 1, 1000, 4000, pcm(3000)))
        assert first.score == pytest.approx(0.16)  # 1000 ms * 16 samples/ms = 16000 -> 0.16
        assert second.score == pytest.approx(0.16)
    finally:
        await adapter.close()
    with pytest.raises(ValueError, match="hop_ms"):
        SerV5Adapter(Path("."), hop_ms=700)


async def test_engine_recovers_from_error_with_a_fresh_worker_and_audio_resumes() -> None:
    modes = iter(["hang_forever", "ok"])
    sink = Sink()
    engine = EmotionEngine(
        lambda: stub_adapter(next(modes, "ok")),
        sink,
        source="local_emotion_model",
        inference_timeout_s=0.15,
        max_consecutive_failures=2,
        recovery_delays_s=(0.1, 0.1),
        ui_min_interval_s=0.0,
    )
    await engine.set_mode(VISUAL)
    engine.bind_session("s1", 1)
    for i in range(3):
        engine.submit(win(i))
        await asyncio.sleep(0.2)
    deadline = asyncio.get_running_loop().time() + 5
    while engine.recoveries == 0 and asyncio.get_running_loop().time() < deadline:
        engine.submit(win(9))
        await asyncio.sleep(0.05)
    assert engine.recoveries == 1 and engine.model_state is ModelState.READY
    seen = len([e for e in sink.events if e.kind == "emotion.observation"])
    engine.submit(win(10))
    await asyncio.sleep(0.4)
    assert len([e for e in sink.events if e.kind == "emotion.observation"]) > seen
    states = [e.payload["model_state"] for e in sink.events if e.kind == "emotion.status"]
    assert "error" in states and states[-1] == "ready"
    await engine.close()


async def test_recovery_gives_up_and_toggling_the_mode_cancels_it() -> None:
    engine = EmotionEngine(
        lambda: stub_adapter("hang_forever"),
        Sink(),
        source="local_emotion_model",
        inference_timeout_s=0.1,
        max_consecutive_failures=1,
        recovery_delays_s=(0.05,),
    )
    await engine.set_mode(VISUAL)
    engine.bind_session("s1", 1)
    engine.submit(win(0))
    await asyncio.sleep(0.9)
    assert engine.model_state is ModelState.ERROR and engine.recoveries == 0  # stays in ERROR
    await engine.set_mode(OFF)
    assert engine.model_state is ModelState.OFF
    await engine.close()


def test_worker_python_resolution_for_dev_and_installed_builds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert worker_python() == sys.executable
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delenv("RELAY_EMOTION_PYTHON", raising=False)
    with pytest.raises(EmotionModelUnavailableError, match="MODEL_NOT_PACKAGED"):
        worker_python()
    monkeypatch.setenv("RELAY_EMOTION_PYTHON", str(tmp_path / "missing.exe"))
    with pytest.raises(EmotionModelUnavailableError, match="EMOTION_PYTHON_MISSING"):
        worker_python()
    fake = tmp_path / "python.exe"
    fake.write_bytes(b"")
    monkeypatch.setenv("RELAY_EMOTION_PYTHON", str(fake))
    assert worker_python() == str(fake)


async def test_adapter_factory_failure_marks_emotion_unavailable_without_raising() -> None:
    def broken() -> SerV5Adapter:
        raise FileNotFoundError("reviewed hash list missing")

    sink = Sink()
    engine = EmotionEngine(broken, sink, source="local_emotion_model")
    result = await engine.set_mode(VISUAL)  # must not raise into the WebSocket handler
    assert result.ok is True
    assert engine.model_state is ModelState.UNAVAILABLE
    await engine.close()


def test_explicit_interpreter_choice_wins_and_is_checked(tmp_path: Path) -> None:
    fake = tmp_path / "python.exe"
    fake.write_bytes(b"")
    assert worker_python(str(fake)) == str(fake)  # user's Settings choice, also in dev mode
    with pytest.raises(EmotionModelUnavailableError, match="EMOTION_PYTHON_MISSING"):
        worker_python(str(tmp_path / "gone.exe"))


async def test_interpreter_without_the_runtime_packages_gets_a_specific_code() -> None:
    adapter = SerV5Adapter(
        Path("."),
        worker_argv=[sys.executable, "-c", "import definitely_missing_module_xyz"],
        verify=False,
    )
    with pytest.raises(EmotionModelUnavailableError, match="RUNTIME_DEPS_MISSING"):
        await adapter.load()
