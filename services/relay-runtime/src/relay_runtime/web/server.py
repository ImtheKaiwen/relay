"""The web backend: static UI, sign-in and one isolated runtime per connected user.

It speaks the desktop protocol, so the browser runs the same UI against it. What differs from
the desktop sidecar:

* every user gets their own ``RuntimeApp`` (own database, approvals, tools, vehicle bridge and
  voice session); nothing is shared but the server-side API key and the daily paid budget;
* sign-in is an access code exchanged for a short-lived token (WebSocket ``/relay/login``);
* the WebSocket upgrade is accepted only from the configured public origin;
* emotion inference is not offered (deployment policy, 09 §8).

TLS is terminated by the reverse proxy in front; this process must not be exposed directly.
Audio, transcripts and access codes are never logged.

    GET /healthz            status for the proxy and orchestrator
    GET /relay/vehicle/...  the operator's licensed vehicle model (needs the token)
    WS  /relay/login        {"code": ...} -> {"token": ...}; {"logout": token}
    WS  /relay/ws           the desktop protocol; first frame ``auth`` with the token
    GET /...                the built UI
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import mimetypes
import secrets
import signal
import time
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any, Final

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from relay_runtime import __version__
from relay_runtime.composition.root import RuntimeApp, RuntimeOptions
from relay_runtime.contracts.envelope import ContractError, parse_command
from relay_runtime.ipc.ws_server import (
    CLOSE_AUTH_FAILED,
    CLOSE_OVERLOADED,
    MAX_FRAME_BYTES,
    UiConnection,
    close_replaced,
    serve_connection,
)
from relay_runtime.observability.redaction import GLOBAL_SECRETS, configure_logging
from relay_runtime.web.access import AccessControl, DailyBudget
from relay_runtime.web.config import ConfigError, WebConfig, load_config

logger = logging.getLogger("relay_runtime.web")

WS_PATH: Final[str] = "/relay/ws"
LOGIN_PATH: Final[str] = "/relay/login"
AUTH_TIMEOUT_S: Final[float] = 5.0
CLOSE_BAD_REQUEST: Final[int] = 4400
CLOSE_RATE_LIMITED: Final[int] = 4429
CLOSE_IDLE: Final[int] = 4408
VEHICLE_FILES: Final[dict[str, tuple[str, str]]] = {
    "/relay/vehicle/manifest": ("vehicle.json", "application/json"),
    "/relay/vehicle/model": ("vehicle.glb", "model/gltf-binary"),
}
NONCE_SLOT: Final[str] = "<style data-csp-nonce></style>"
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("font/woff2", ".woff2")


def content_security_policy(nonce: str) -> str:
    return (
        "default-src 'self'; script-src 'self'; "
        f"style-src 'self' 'nonce-{nonce}'; img-src 'self' data:; font-src 'self'; "
        "connect-src 'self'; media-src 'self' blob:; worker-src 'self'; object-src 'none'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    )


def _response(
    status: HTTPStatus, body: bytes, content_type: str, extra: dict[str, str] | None = None
) -> Response:
    headers = Headers()
    headers["Content-Type"] = content_type
    headers["Content-Length"] = str(len(body))
    headers["Connection"] = "close"
    headers["X-Content-Type-Options"] = "nosniff"
    headers["Referrer-Policy"] = "no-referrer"
    headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
    for name, value in (extra or {}).items():
        headers[name] = value
    return Response(status.value, status.phrase, headers, body)


def _text(status: HTTPStatus, message: str) -> Response:
    return _response(status, message.encode(), "text/plain; charset=utf-8")


@dataclass(slots=True)
class _User:
    app: RuntimeApp
    connection: UiConnection
    active_at: float


class WebServer:
    def __init__(self, config: WebConfig) -> None:
        self.config = config
        config.data_dir.mkdir(parents=True, exist_ok=True)
        self.access = AccessControl(config.users, config.token_ttl_s)
        self.budget = DailyBudget(
            config.data_dir / "live-budget.json",
            config.live_per_user_per_day,
            config.live_per_day,
        )
        self.users: dict[str, _User] = {}
        self._server: Server | None = None
        self._reaper: asyncio.Task[None] | None = None
        self._connections = 0
        if config.openai_api_key:
            GLOBAL_SECRETS.register(config.openai_api_key)
        for code in config.users.values():
            GLOBAL_SECRETS.register(code)

    # ------------------------------------------------------------------ lifecycle
    async def start(self) -> int:
        self._server = await serve(
            self._handle,
            self.config.host,
            self.config.port,
            process_request=self._process_request,
            max_size=MAX_FRAME_BYTES,
            max_queue=16,
            ping_interval=20,
            ping_timeout=20,
            close_timeout=3,
            compression=None,
            server_header=None,
        )
        self._reaper = asyncio.create_task(self._reap_idle(), name="relay-web-idle")
        return int(next(iter(self._server.sockets)).getsockname()[1])

    async def close(self) -> None:
        if self._reaper is not None:
            self._reaper.cancel()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
        for name in list(self.users):
            await self._drop(name)

    async def _drop(self, name: str) -> None:
        user = self.users.pop(name, None)
        if user is not None:
            with contextlib.suppress(Exception):
                await user.app.shutdown()

    async def _reap_idle(self) -> None:
        while True:
            await asyncio.sleep(min(30.0, max(1.0, self.config.idle_timeout_s / 4)))
            limit = time.monotonic() - self.config.idle_timeout_s
            for user in list(self.users.values()):
                if user.active_at < limit and user.app.session is None:
                    with contextlib.suppress(Exception):
                        await user.connection.ws.close(CLOSE_IDLE, "idle")

    # ------------------------------------------------------------------ HTTP
    def _process_request(self, connection: ServerConnection, request: Request) -> Response | None:
        path = request.path
        if "?" in path:
            return _text(HTTPStatus.BAD_REQUEST, "query not allowed")
        if path in {WS_PATH, LOGIN_PATH}:
            if request.headers.get("Origin") != self.config.public_origin:
                return _text(HTTPStatus.FORBIDDEN, "origin not allowed")
            return None  # continue the WebSocket upgrade
        if path == "/healthz":
            body = json.dumps(
                {"status": "ok", "version": __version__, "connected": len(self.users)}
            ).encode()
            return _response(HTTPStatus.OK, body, "application/json", {"Cache-Control": "no-store"})
        if path in VEHICLE_FILES:
            return self._vehicle(path, request)
        return self._static(path)

    def _vehicle(self, path: str, request: Request) -> Response:
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme != "Bearer" or self.access.user_for(token) is None:
            return _text(HTTPStatus.UNAUTHORIZED, "sign in first")
        name, content_type = VEHICLE_FILES[path]
        folder = self.config.vehicle_dir
        file = folder / name if folder else None
        if file is None or not file.is_file():
            return _text(HTTPStatus.NOT_FOUND, "no vehicle model")
        return _response(
            HTTPStatus.OK, file.read_bytes(), content_type, {"Cache-Control": "private, no-store"}
        )

    def _static(self, path: str) -> Response:
        root = self.config.static_dir.resolve()
        relative = path.lstrip("/") or "index.html"
        file = (root / relative).resolve()
        if not file.is_relative_to(root) or not file.is_file():
            if "." in Path(relative).name:
                return _text(HTTPStatus.NOT_FOUND, "not found")
            file = root / "index.html"
            if not file.is_file():
                return _text(HTTPStatus.NOT_FOUND, "the web UI is not built")
        if file.name == "index.html":
            nonce = secrets.token_urlsafe(18)
            html = file.read_text(encoding="utf-8").replace(
                NONCE_SLOT, f'<style data-csp-nonce nonce="{nonce}"></style>'
            )
            return _response(
                HTTPStatus.OK,
                html.encode(),
                "text/html; charset=utf-8",
                {
                    "Content-Security-Policy": content_security_policy(nonce),
                    "Cache-Control": "no-store",
                },
            )
        content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        cache = "public, max-age=31536000, immutable" if "assets" in file.parts else "no-cache"
        return _response(HTTPStatus.OK, file.read_bytes(), content_type, {"Cache-Control": cache})

    # ------------------------------------------------------------------ WebSocket
    def _address(self, ws: ServerConnection) -> str:
        if self.config.trust_forwarded_for and ws.request is not None:
            forwarded = ws.request.headers.get("X-Forwarded-For", "")
            if forwarded:
                return forwarded.rsplit(",", 1)[-1].strip()[:64]  # added by our own proxy
        peer = ws.remote_address
        return str(peer[0]) if peer else "unknown"

    async def _first_message(self, ws: ServerConnection) -> str | None:
        try:
            raw = await asyncio.wait_for(ws.recv(), AUTH_TIMEOUT_S)
        except (TimeoutError, ConnectionClosed):
            return None
        return raw if isinstance(raw, str) and len(raw) <= 2048 else None

    async def _handle(self, ws: ServerConnection) -> None:
        path = ws.request.path if ws.request is not None else ""
        with contextlib.suppress(ConnectionClosed):
            if path == LOGIN_PATH:
                await self._login(ws)
            else:
                await self._session(ws)

    async def _login(self, ws: ServerConnection) -> None:
        raw = await self._first_message(ws)
        try:
            message: Any = json.loads(raw) if raw else None
        except ValueError:
            message = None
        if not isinstance(message, dict):
            await ws.close(CLOSE_BAD_REQUEST, "bad request")
            return
        if isinstance(message.get("logout"), str):
            token = message["logout"]
            user = self.access.user_for(token)
            self.access.revoke(token)
            if user and user in self.users:
                await self.users[user].connection.ws.close(CLOSE_AUTH_FAILED, "signed out")
            await ws.close(1000, "signed out")
            return
        if not self.access.allow_attempt(self._address(ws)):
            await ws.close(CLOSE_RATE_LIMITED, "too many attempts")
            return
        result = self.access.login(str(message.get("code", "")))
        if result is None:
            logger.info("sign-in refused")
            await ws.close(CLOSE_AUTH_FAILED, "not accepted")
            return
        name, token = result
        await ws.send(
            json.dumps({"token": token, "user": name, "expires_in": self.config.token_ttl_s})
        )
        await ws.close(1000, "done")

    async def _session(self, ws: ServerConnection) -> None:
        raw = await self._first_message(ws)
        token = ""
        if raw:
            with contextlib.suppress(ContractError):
                envelope, payload = parse_command(raw)
                if envelope.type == "auth":
                    token = str(getattr(payload, "token", ""))
        name = self.access.user_for(token) if token else None
        if name is None:
            await ws.close(CLOSE_AUTH_FAILED, "authentication failed")
            return
        previous = self.users.get(name)
        if previous is None and len(self.users) >= self.config.max_connections:
            await ws.close(CLOSE_OVERLOADED, "server full")
            return
        if previous is not None:
            await close_replaced(previous.connection)
            await self._drop(name)
        self._connections += 1
        connection = UiConnection(connection_id=f"web-{self._connections}", ws=ws)
        user = _User(self._runtime(name), connection, time.monotonic())
        self.users[name] = user

        def active() -> None:
            user.active_at = time.monotonic()

        try:
            await serve_connection(connection, user.app, on_activity=active)
        finally:
            if self.users.get(name) is user:
                await self._drop(name)

    def _runtime(self, name: str) -> RuntimeApp:
        """A runtime of this user alone. Identity comes from the token, never from messages."""
        app = RuntimeApp(
            RuntimeOptions(
                data_dir=self.config.data_dir / "users" / name,
                allow_live=self.config.allow_live,
                allow_fake=self.config.allow_test_provider,
                live_budget=self.budget.for_user(name),
                emotion_allowed=False,
            )
        )
        if self.config.openai_api_key:
            app.secrets.set_openai_key(self.config.openai_api_key)
        return app


async def _main() -> int:
    try:
        config = load_config()
    except ConfigError as error:
        logger.error("configuration: %s", error)
        return 2
    server = WebServer(config)
    port = await server.start()
    logger.info("relay web listening on %s:%d", config.host, port)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(signum, stop.set)
    try:
        await stop.wait()
    finally:
        await server.close()
    return 0


def main() -> None:
    configure_logging("INFO")
    raise SystemExit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
