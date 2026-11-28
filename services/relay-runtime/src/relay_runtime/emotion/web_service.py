"""Emotion inference for the web distribution: one shared model, many isolated sessions.

Same classifier, hash gate, windowing and result contract as the desktop build. The model is
loaded once; every connection has its own audio buffer and label history, which are discarded
when it closes. Pending work is one window per session (the newest wins), so a slow machine
drops windows instead of building a backlog. This process holds no provider key and sends
nothing anywhere except back to the connection that sent the audio. Audio and results are
never logged or stored.

It is only the emotion service: a web voice backend (Gateway/Agent) does not exist yet.

Protocol (one WebSocket per user session, TLS terminated by the proxy in front):

1. client text: ``{"type":"start","token":...,"consent_version":...,"local_analysis_consent":true}``
2. server text: ``{"type":"ready","session_id":...,"model_status":"ready",...}``
3. client binary: 16 kHz mono PCM16, at most 200 ms per message
4. server text: ``{"type":"observation", ...}`` (the desktop ``emotion.observation`` payload)

``GET /healthz`` answers 200 once the model is loaded, 503 otherwise.
"""

from __future__ import annotations

import asyncio
import hmac
import http
import json
import logging
import os
import secrets
import signal
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from relay_runtime.emotion.adapters.ser_v5 import (
    DEFAULT_RUNTIME_HOP_MS,
    LABELS,
    WINDOW_MS,
    build_manifest,
    load_reviewed,
    verify_model_dir,
)
from relay_runtime.emotion.adapters.ser_v5_worker import analyze, load_runtime
from relay_runtime.emotion.contract import AudioWindow, ModelManifest, RawInference
from relay_runtime.emotion.engine import CONSENT_VERSION, PcmWindower, normalize

logger = logging.getLogger("relay.emotion.web")

SAMPLE_RATE: Final[int] = 16_000
MAX_MESSAGE_BYTES: Final[int] = 6_400  # 200 ms
MIN_TOKEN_CHARS: Final[int] = 24
START_TIMEOUT_S: Final[float] = 5.0
IDLE_TIMEOUT_S: Final[float] = 120.0
LOAD_RETRY_DELAYS_S: Final[tuple[float, ...]] = (5.0, 15.0, 45.0)
# Audio may arrive at most this much faster than real time (bounds CPU per session).
MAX_AHEAD_S: Final[float] = 5.0
# close codes
BAD_REQUEST: Final[int] = 4400
UNAUTHORIZED: Final[int] = 4401
UNAVAILABLE: Final[int] = 4503
FULL: Final[int] = 4429


class SharedModel:
    """The ONNX sessions, loaded once; hands out independent per-session streams."""

    def __init__(self, model_dir: Path, threads: int = 1) -> None:
        self._dir = model_dir
        self._threads = threads
        self._reviewed = load_reviewed()
        self.manifest: ModelManifest = build_manifest(self._reviewed, DEFAULT_RUNTIME_HOP_MS)
        self.loads = 0
        self._new: Callable[[], Any] | None = None
        self._np: Any = None
        self._hop = 0

    def load(self) -> None:
        verify_model_dir(self._dir, self._reviewed)
        new_processor, np, labels, hop = load_runtime(self._dir.resolve(), self._threads)
        if labels != list(LABELS):
            raise RuntimeError("MODEL_LABELS_MISMATCH")
        self._new, self._np, self._hop = new_processor, np, hop
        self.loads += 1

    def stream(self) -> Any:
        assert self._new is not None
        return self._new()

    def analyze(self, stream: Any, pcm: bytes, *, refill: bool, stride: int) -> RawInference:
        result = analyze(stream, self._np, pcm, refill=refill, stride=stride)
        return RawInference(result["label"], result["score"], result["quality"])


@dataclass(frozen=True, slots=True)
class Settings:
    token: str
    max_sessions: int = 8
    workers: int = 1
    allowed_origins: tuple[str, ...] = ()
    idle_timeout_s: float = IDLE_TIMEOUT_S

    def __post_init__(self) -> None:
        if len(self.token) < MIN_TOKEN_CHARS:
            raise ValueError(f"the service token needs at least {MIN_TOKEN_CHARS} characters")
        if self.max_sessions < 1 or self.workers < 1:
            raise ValueError("max_sessions and workers must be positive")


class _Session:
    def __init__(self, session_id: str, stream: Any) -> None:
        self.id = session_id
        self.stream = stream
        self.windower = PcmWindower(
            sample_rate_hz=SAMPLE_RATE, window_ms=WINDOW_MS, hop_ms=DEFAULT_RUNTIME_HOP_MS
        )
        self.pending: AudioWindow | None = None  # newest window only
        self.wake = asyncio.Event()
        self.analyzed_start: int | None = None
        self.received_ms = 0
        self.dropped = 0


class EmotionService:
    def __init__(self, model: Any, settings: Settings) -> None:
        self._model = model
        self._settings = settings
        self._pool = ThreadPoolExecutor(settings.workers, thread_name_prefix="relay-ser")
        self._sessions: dict[str, _Session] = {}
        self._ready = False
        self._loader: asyncio.Task[None] | None = None
        self._server: Server | None = None
        self.inferences = 0

    @property
    def model_status(self) -> str:
        if self._ready:
            return "ready"
        return "loading" if self._loader and not self._loader.done() else "unavailable"

    @property
    def session_count(self) -> int:
        return len(self._sessions)

    def health(self) -> dict[str, Any]:
        return {
            "model_status": self.model_status,
            "sessions": len(self._sessions),
            "max_sessions": self._settings.max_sessions,
            "workers": self._settings.workers,
            "inferences": self.inferences,
        }

    # ------------------------------------------------------------------ lifecycle
    async def start(self, host: str, port: int) -> int:
        self._loader = asyncio.create_task(self._load())
        self._server = await serve(
            self._handle,
            host,
            port,
            process_request=self._process_request,
            max_size=MAX_MESSAGE_BYTES,
            max_queue=16,
            compression=None,
            close_timeout=2.0,  # a flooding client cannot hold a refused connection open
        )
        return int(next(iter(self._server.sockets)).getsockname()[1])

    async def close(self) -> None:
        if self._loader is not None:
            self._loader.cancel()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
        self._sessions.clear()
        self._pool.shutdown(wait=True, cancel_futures=True)

    async def _load(self) -> None:
        loop = asyncio.get_running_loop()
        for delay in (0.0, *LOAD_RETRY_DELAYS_S):
            await asyncio.sleep(delay)
            started = time.perf_counter()
            try:
                await loop.run_in_executor(self._pool, self._model.load)
            except Exception as error:
                logger.warning("model load failed: %s", type(error).__name__)
                continue
            self._ready = True
            logger.info("model loaded in %.1f s", time.perf_counter() - started)
            return
        logger.error("model unavailable; restart the service after fixing the model folder")

    # ------------------------------------------------------------------ requests
    def _process_request(self, connection: ServerConnection, request: Request) -> Response | None:
        if request.path == "/healthz":
            status = http.HTTPStatus.OK if self._ready else http.HTTPStatus.SERVICE_UNAVAILABLE
            return connection.respond(status, json.dumps(self.health()))
        origin = request.headers.get("Origin")
        allowed = self._settings.allowed_origins
        if origin is not None and origin not in allowed:
            return connection.respond(http.HTTPStatus.FORBIDDEN, "origin not allowed")
        return None

    async def _handle(self, ws: ServerConnection) -> None:
        session: _Session | None = None
        worker: asyncio.Task[None] | None = None
        try:
            session = await self._open(ws)
            if session is None:
                return
            worker = asyncio.create_task(self._analyze(ws, session))
            await self._receive(ws, session)
        except ConnectionClosed:
            pass
        finally:
            if worker is not None:
                worker.cancel()
            if session is not None:
                self._sessions.pop(session.id, None)
                session.windower.clear()
                session.pending = None

    async def _open(self, ws: ServerConnection) -> _Session | None:
        try:
            message = await asyncio.wait_for(ws.recv(), START_TIMEOUT_S)
            start = json.loads(message) if isinstance(message, str) else None
        except (TimeoutError, ValueError):
            start = None
        if not isinstance(start, dict) or start.get("type") != "start":
            await ws.close(BAD_REQUEST, "start expected")
            return None
        token = str(start.get("token", "")).encode()
        if not hmac.compare_digest(token, self._settings.token.encode()):
            await ws.close(UNAUTHORIZED, "unauthorized")
            return None
        if (
            start.get("consent_version") != CONSENT_VERSION
            or start.get("local_analysis_consent") is not True
        ):
            await ws.close(BAD_REQUEST, "consent required")
            return None
        if not self._ready:
            await ws.close(UNAVAILABLE, "model " + self.model_status)
            return None
        if len(self._sessions) >= self._settings.max_sessions:
            await ws.close(FULL, "no free session")
            return None
        session = _Session(f"web-{secrets.token_hex(10)}", self._model.stream())
        self._sessions[session.id] = session
        await ws.send(
            json.dumps(
                {
                    "type": "ready",
                    "session_id": session.id,
                    "model_status": "ready",
                    "model_id": self._model.manifest.model_id,
                    "sample_rate_hz": SAMPLE_RATE,
                }
            )
        )
        return session

    async def _receive(self, ws: ServerConnection, session: _Session) -> None:
        started = time.monotonic()
        while True:
            try:
                message = await asyncio.wait_for(ws.recv(), self._settings.idle_timeout_s)
            except TimeoutError:
                await ws.close(1000, "idle")
                return
            if not isinstance(message, bytes) or len(message) % 2:
                await ws.close(BAD_REQUEST, "pcm16 expected")
                return
            timestamp = session.received_ms
            session.received_ms += len(message) // 2 * 1000 // SAMPLE_RATE
            if session.received_ms / 1000 - (time.monotonic() - started) > MAX_AHEAD_S:
                await ws.close(BAD_REQUEST, "faster than real time")
                return
            window = session.windower.push(
                message, timestamp_ms=timestamp, session_id=session.id, turn_id=1
            )
            if window is not None:
                session.dropped += session.pending is not None
                session.pending = window
                session.wake.set()

    async def _analyze(self, ws: ServerConnection, session: _Session) -> None:
        loop = asyncio.get_running_loop()
        stride = DEFAULT_RUNTIME_HOP_MS * SAMPLE_RATE // 1000
        while True:
            await session.wake.wait()
            session.wake.clear()
            window, session.pending = session.pending, None
            if window is None:
                continue
            previous, session.analyzed_start = session.analyzed_start, window.start_mono_ms
            refill = previous is None or window.start_mono_ms - previous != DEFAULT_RUNTIME_HOP_MS
            began = time.perf_counter()
            try:
                raw = await loop.run_in_executor(
                    self._pool,
                    lambda w=window, r=refill: self._model.analyze(
                        session.stream, w.pcm_mono, refill=r, stride=stride
                    ),
                )
            except Exception as error:
                logger.warning("inference failed: %s", type(error).__name__)
                raw = RawInference(None, None, "error")
            self.inferences += 1
            observation = normalize(
                self._model.manifest,
                window,
                raw,
                source="local_emotion_model",
                latency_ms=(time.perf_counter() - began) * 1000,
                model_status="ready",
            )
            if observation is None:
                continue
            try:
                await ws.send(json.dumps({"type": "observation", **observation.public()}))
            except ConnectionClosed:
                return


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


async def _main() -> None:
    model = SharedModel(
        Path(os.environ.get("RELAY_EMOTION_MODEL_DIR", "/models/ser_v5_runtime")),
        _env_int("RELAY_EMOTION_THREADS", 1),
    )
    origins = os.environ.get("RELAY_WEB_ALLOWED_ORIGINS", "")
    service = EmotionService(
        model,
        Settings(
            token=os.environ.get("RELAY_WEB_EMOTION_TOKEN", ""),
            max_sessions=_env_int("RELAY_WEB_MAX_SESSIONS", 8),
            workers=_env_int("RELAY_WEB_WORKERS", 1),
            allowed_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
        ),
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    if os.name != "nt":
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(signum, stop.set)
    host = os.environ.get("RELAY_WEB_HOST", "127.0.0.1")
    port = await service.start(host, _env_int("RELAY_WEB_PORT", 8000))
    logger.info("emotion service listening on %s:%d", host, port)
    try:
        await stop.wait()
    finally:
        await service.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(_main())
