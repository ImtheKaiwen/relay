"""Adapter for the local SER v5 ONNX runtime (third-party, rights NOT cleared for redistribution).

What this module does:

* verifies the model folder against the committed reviewed-hash list (``ser_v5_reviewed.json``) and
  refuses unknown executable/importable files, symlinks and path escapes - before anything is run;
* builds the Relay ``ModelManifest`` from the verified files (int8 ONNX artifact, 16 kHz mono,
  3 s window, 0.5 s hop, 7 labels of the shipped classifier head);
* runs inference in a separate worker process (``ser_v5_worker``) so a model crash, a hang or a slow
  inference can never block or close the Gateway voice session.

Nothing from the model folder is copied into this repository. The model's licence limits use to
"measurement and integration trials" and forbids redistribution; packaging stays BLOCKED_RIGHTS
(documents/09_EMOTION_ENGINE.md).
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Final

from relay_runtime.emotion.adapters.ser_v5_worker import FLAG_GAP, HEADER, MAGIC, STRIDE_SHIFT
from relay_runtime.emotion.contract import (
    AudioWindow,
    ManifestArtifact,
    ManifestInput,
    ManifestOutput,
    ManifestRights,
    ModelManifest,
    RawInference,
)
from relay_runtime.emotion.inference import EmotionModelUnavailableError

logger = logging.getLogger(__name__)

REVIEWED_FILE: Final[Path] = Path(__file__).with_name("ser_v5_reviewed.json")
ARTIFACT_PATH: Final[str] = "models/model_emb_int8.onnx"
# The classifier head's classes (ser/demo/emotion_head.npz, read-only check at test time).
LABELS: Final[tuple[str, ...]] = (
    "angry",
    "disgust",
    "fear",
    "happy",
    "neutral",
    "sad",
    "surprise",
)
WINDOW_MS: Final[int] = 3000
HOP_MS: Final[int] = 500
# Decision cadence knob: 0.5 s is the vendor-measured grid; larger strides cut CPU proportionally.
# Runtime default: the measured step cost on a typical laptop (~0.4-0.7 s at one thread) exceeds a
# 0.5 s budget, so scoring every second keeps the cadence regular and halves CPU. Override with
# RELAY_EMOTION_HOP_MS=500 for the vendor grid.
DEFAULT_RUNTIME_HOP_MS: Final[int] = 1000
ALLOWED_HOPS_MS: Final[frozenset[int]] = frozenset({500, 1000, 1500, 2000})
# Relay UI heuristic, NOT a calibrated threshold: 7 classes -> uniform is 0.143.
UNCERTAIN_THRESHOLD: Final[float] = 0.30
EXECUTABLE_SUFFIXES: Final[frozenset[str]] = frozenset(
    {".py", ".pyc", ".pyd", ".dll", ".exe", ".bat", ".cmd", ".ps1", ".so", ".dylib", ".sh", ".vbs"}
)
MAX_OUTSTANDING: Final[int] = 2
RESTARTS_ALLOWED: Final[int] = 2


class ModelIntegrityError(EmotionModelUnavailableError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_reviewed() -> dict[str, dict[str, Any]]:
    data = json.loads(REVIEWED_FILE.read_text(encoding="utf-8"))
    return dict(data["files"])


def verify_model_dir(model_dir: Path, reviewed: dict[str, dict[str, Any]] | None = None) -> Path:
    """Static, non-executing integrity check; raises ``ModelIntegrityError`` (UPPER_CASE code)."""
    reviewed = reviewed if reviewed is not None else load_reviewed()
    if not model_dir.is_dir():
        raise ModelIntegrityError("MODEL_DIR_MISSING")
    root = model_dir.resolve()
    seen: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        if "__pycache__" in dirnames:
            raise ModelIntegrityError("MODEL_UNEXPECTED_FILE")
        for name in [*dirnames, *filenames]:
            entry = Path(dirpath, name)
            if entry.is_symlink():
                raise ModelIntegrityError("MODEL_SYMLINK_REFUSED")
            if root not in entry.resolve().parents:
                raise ModelIntegrityError("MODEL_PATH_ESCAPE")
        for name in filenames:
            rel = Path(dirpath, name).relative_to(root).as_posix()
            seen.add(rel)
            if rel not in reviewed and Path(name).suffix.lower() in EXECUTABLE_SUFFIXES:
                raise ModelIntegrityError("MODEL_UNEXPECTED_CODE")
    for rel, expected in reviewed.items():
        if rel not in seen:
            raise ModelIntegrityError("MODEL_FILE_MISSING")
        target = root / rel
        if target.stat().st_size != expected["bytes"]:
            raise ModelIntegrityError("MODEL_INTEGRITY_FAILED")
        if _sha256(target) != expected["sha256"]:
            raise ModelIntegrityError("MODEL_INTEGRITY_FAILED")
    return root


def build_manifest(
    reviewed: dict[str, dict[str, Any]] | None = None, hop_ms: int = HOP_MS
) -> ModelManifest:
    reviewed = reviewed if reviewed is not None else load_reviewed()
    artifact = reviewed[ARTIFACT_PATH]
    return ModelManifest(
        schema_version="1",
        model_id="ser-v5-runtime-int8",
        version="2026-11-15",
        artifact=ManifestArtifact(
            path=ARTIFACT_PATH,
            sha256=artifact["sha256"],
            format="onnx",
            size_bytes=artifact["bytes"],
        ),
        rights=ManifestRights(
            owner="SER v5 authors (see KULLANIM.md shipped with the model)",
            license="Integration/measurement trial only; redistribution NOT permitted",
            redistribution_approved=False,
            evidence_ref=None,
        ),
        input=ManifestInput(
            modality="audio",
            sample_rate_hz=16000,
            channels=1,
            window_ms=WINDOW_MS,
            hop_ms=hop_ms,
        ),
        preprocessing_version="whisper-log-mel80+silero-vad-v5+prosody/ser_v5_runtime",
        output=ManifestOutput(
            labels=list(LABELS),
            score_semantics="softmax",
            calibration_version=None,
            uncertain_threshold=UNCERTAIN_THRESHOLD,
        ),
        runtime="onnxruntime-cpu",
    )


WORKER_MODULE: Final[str] = "relay_runtime.emotion.adapters.ser_v5_worker"
#: First argument that turns the frozen sidecar executable into the emotion worker.
WORKER_FLAG: Final[str] = "--emotion-worker"


def worker_command(model_dir: Path, threads: int, configured: str | None = None) -> list[str]:
    """argv of the isolated worker process.

    * Installed (frozen) build, normal case: the sidecar executable itself is started again with
      ``--emotion-worker`` (numpy/onnxruntime are bundled; no Python install, venv or path needed).
    * Development: ``python -I -B -m <worker module>`` with the sidecar's own interpreter.
    * Developer override: an explicit interpreter (Settings in developer mode, or
      ``RELAY_EMOTION_PYTHON`` for a frozen build); it must exist.
    The model folder is hash-gated in every case and the worker gets an allow-list environment.
    """
    frozen = bool(getattr(sys, "frozen", False))
    explicit = configured or (os.environ.get("RELAY_EMOTION_PYTHON") if frozen else None)
    if explicit:
        if not Path(explicit).is_file():
            raise EmotionModelUnavailableError("EMOTION_PYTHON_MISSING")
        return [explicit, "-I", "-B", "-m", WORKER_MODULE, str(model_dir), str(threads)]
    if frozen:
        return [sys.executable, WORKER_FLAG, str(model_dir), str(threads)]
    return [sys.executable, "-I", "-B", "-m", WORKER_MODULE, str(model_dir), str(threads)]


def _worker_env() -> dict[str, str]:
    """Allow-list environment: the worker never sees API keys or any other secret."""
    keep = ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "LANG", "LC_ALL")
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["OMP_NUM_THREADS"] = "1"
    return env


class SerV5Adapter:
    """EmotionModelAdapter backed by a supervised worker process."""

    def __init__(
        self,
        model_dir: Path,
        *,
        threads: int = 1,
        hop_ms: int = HOP_MS,
        python: str | None = None,
        worker_argv: list[str] | None = None,
        verify: bool = True,
    ) -> None:
        self._dir = model_dir
        self._threads = threads
        self._worker_argv = worker_argv
        self._verify = verify
        self._reviewed = load_reviewed()
        if hop_ms not in ALLOWED_HOPS_MS:
            raise ValueError("hop_ms must be a multiple of 500 ms between 500 and 2000")
        self._hop_ms = hop_ms
        self._python = python
        self._manifest = build_manifest(self._reviewed, hop_ms)
        self._proc: asyncio.subprocess.Process | None = None
        self._lock = asyncio.Lock()
        self._next_id = 0
        self._outstanding = 0
        self._last_start_ms: int | None = None
        self._restarts = 0
        self._reapers: set[asyncio.Future[int]] = set()
        self.load_ms: float | None = None

    @property
    def manifest(self) -> ModelManifest:
        return self._manifest

    # ------------------------------------------------------------------ lifecycle
    async def load(self) -> None:
        if self._worker_argv is None:
            worker_command(self._dir, self._threads, self._python)  # fail fast on a bad override
        if self._verify:
            await asyncio.to_thread(verify_model_dir, self._dir, self._reviewed)
        await self._spawn()

    async def _spawn(self) -> None:
        argv = self._worker_argv or worker_command(self._dir, self._threads, self._python)
        kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env=_worker_env(),
            **kwargs,
        )
        assert proc.stdout is not None
        try:
            line = await proc.stdout.readline()
        except Exception:
            self._kill(proc)
            raise
        if not line:
            # No handshake at all: a bare ``-m relay_runtime...`` import failure exits with code 1
            # (numpy/onnxruntime/relay_runtime missing in the chosen interpreter).
            try:
                code = await asyncio.wait_for(proc.wait(), 3.0)
            except TimeoutError:
                code = None
            self._kill(proc)
            raise EmotionModelUnavailableError(
                "RUNTIME_DEPS_MISSING" if code == 1 else "MODEL_LOAD_FAILED"
            )
        try:
            ready = json.loads(line)
        except ValueError:
            ready = {}
        if ready.get("type") != "ready":
            self._kill(proc)
            code = ready.get("code")
            if not isinstance(code, str) or not code.isupper():
                code = "MODEL_LOAD_FAILED"
            raise EmotionModelUnavailableError(code)
        if list(ready.get("labels", [])) != list(LABELS):
            self._kill(proc)
            raise EmotionModelUnavailableError("MODEL_LABELS_MISMATCH")
        self._proc = proc
        self._outstanding = 0
        self._last_start_ms = None
        self.load_ms = float(ready.get("load_ms", 0.0))

    def _kill(self, proc: asyncio.subprocess.Process) -> None:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        if self._proc is proc:
            self._proc = None  # the next window respawns (bounded by RESTARTS_ALLOWED)
        self._outstanding = 0
        task = asyncio.ensure_future(proc.wait())  # reap so no transport outlives the loop
        self._reapers.add(task)
        task.add_done_callback(self._reapers.discard)

    async def close(self) -> None:
        proc, self._proc = self._proc, None
        if self._reapers:
            await asyncio.gather(*self._reapers, return_exceptions=True)
        if proc is None:
            return
        with contextlib.suppress(Exception):
            if proc.stdin is not None:
                proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), 1.0)
        except (TimeoutError, asyncio.CancelledError):
            self._kill(proc)
            await asyncio.gather(*self._reapers, return_exceptions=True)

    # ------------------------------------------------------------------ inference
    async def infer(self, window: AudioWindow) -> RawInference:
        if self._proc is None or self._proc.returncode is not None:
            self._proc = None
            await self._restart()
        proc = self._proc
        assert proc is not None and proc.stdin is not None and proc.stdout is not None
        if self._outstanding >= MAX_OUTSTANDING:
            raise EmotionModelUnavailableError("INFERENCE_BUSY")
        contiguous = (
            self._last_start_ms is not None
            and window.start_mono_ms - self._last_start_ms == self._hop_ms
        )
        self._last_start_ms = window.start_mono_ms
        self._next_id = (self._next_id + 1) & 0xFFFFFFFF
        request_id = self._next_id
        samples = len(window.pcm_mono) // 2
        stride = self._hop_ms * 16  # new samples since the previous window (16 kHz)
        flags = (stride << STRIDE_SHIFT) | (0 if contiguous else FLAG_GAP)
        header = HEADER.pack(MAGIC, request_id, samples, flags)
        writing = True
        try:
            async with self._lock:
                proc.stdin.write(header + window.pcm_mono[: samples * 2])
                await proc.stdin.drain()
                writing = False
                self._outstanding += 1  # sent, reply not yet consumed
                while True:
                    line = await proc.stdout.readline()
                    if not line:
                        raise EmotionModelUnavailableError("WORKER_EXITED")
                    self._outstanding = max(0, self._outstanding - 1)
                    reply = json.loads(line)
                    if reply.get("id") == request_id:
                        break  # earlier abandoned replies were consumed and dropped above
        except BaseException as error:
            if writing or isinstance(error, EmotionModelUnavailableError | ValueError):
                self._kill(proc)  # half-written frame / dead worker: respawn on next window
            raise
        if not reply.get("ok"):
            raise EmotionModelUnavailableError("INFERENCE_FAILED")
        score = reply.get("score")
        return RawInference(
            label=reply.get("label"),
            score=float(score) if score is not None else None,
            quality=reply.get("quality", "error"),
        )

    async def _restart(self) -> None:
        if self._restarts >= RESTARTS_ALLOWED:
            raise EmotionModelUnavailableError("WORKER_RESTART_LIMIT")
        self._restarts += 1
        logger.warning("emotion worker not running; restarting (%d)", self._restarts)
        await self._spawn()


__all__ = [
    "ModelIntegrityError",
    "SerV5Adapter",
    "build_manifest",
    "load_reviewed",
    "verify_model_dir",
]
