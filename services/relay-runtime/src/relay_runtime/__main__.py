"""Sidecar entry point: ``python -m relay_runtime`` (dev) / ``relay-runtime.exe`` (packaged)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
from pathlib import Path

from pydantic import ValidationError

from relay_runtime import __version__
from relay_runtime.composition.root import RuntimeApp, RuntimeOptions
from relay_runtime.ipc.control import (
    BOOTSTRAP_TIMEOUT_S,
    ControlChannel,
    parse_bootstrap,
    parse_command,
    ready_message,
)
from relay_runtime.ipc.ws_server import RuntimeWsServer
from relay_runtime.observability.redaction import GLOBAL_SECRETS, configure_logging

logger = logging.getLogger("relay_runtime")

EXIT_BOOTSTRAP = 2
EXIT_STARTUP = 3


async def run(channel: ControlChannel) -> int:
    channel.start(asyncio.get_running_loop())
    try:
        line = await asyncio.wait_for(channel.read(), BOOTSTRAP_TIMEOUT_S)
        if line is None:
            return EXIT_BOOTSTRAP
        bootstrap = parse_bootstrap(line)
    except (TimeoutError, ValidationError, ValueError):
        channel.write({"type": "fatal", "code": "BOOTSTRAP_INVALID"})
        return EXIT_BOOTSTRAP
    GLOBAL_SECRETS.register(bootstrap.ws_token)

    app = RuntimeApp(
        RuntimeOptions(
            data_dir=Path(bootstrap.data_dir),
            allow_live=bootstrap.allow_live,
            emotion_dev_preview=bootstrap.emotion_dev_preview,
            emotion_model_dir=Path(bootstrap.emotion_model_dir)
            if bootstrap.emotion_model_dir
            else None,
            emotion_python=bootstrap.emotion_python,
            emotion_allowed=bootstrap.emotion_allowed,
        )
    )
    server = RuntimeWsServer(
        token=bootstrap.ws_token,
        handler=app,
        allowed_origins=frozenset(bootstrap.allowed_origins),
    )
    try:
        port = await server.start()
    except OSError:
        channel.write({"type": "fatal", "code": "SIDECAR_START_FAILED"})
        await app.shutdown()
        return EXIT_STARTUP
    channel.write(ready_message(port, __version__))
    logger.info("runtime ready on loopback port %d", port)

    try:
        while True:
            line = await channel.read()
            if line is None:
                logger.info("control channel closed by host; shutting down")
                break
            try:
                command = parse_command(line)
            except (ValidationError, ValueError):
                channel.write({"type": "ack", "id": None, "ok": False, "error": "INVALID_COMMAND"})
                continue
            if command.type == "health":
                channel.write({"type": "health.result", "id": command.id, "health": app.health()})
            elif command.type == "credential.set":
                if command.secret is None or command.provider != "openai":
                    channel.write(
                        {"type": "ack", "id": command.id, "ok": False, "error": "INVALID"}
                    )
                    continue
                app.secrets.set_openai_key(command.secret)
                channel.write({"type": "ack", "id": command.id, "ok": True, "error": None})
                app.on_credentials_changed()
            elif command.type == "credential.clear":
                app.secrets.clear()
                channel.write({"type": "ack", "id": command.id, "ok": True, "error": None})
                app.on_credentials_changed()
            elif command.type == "shutdown":
                channel.write({"type": "ack", "id": command.id, "ok": True, "error": None})
                break
    finally:
        with contextlib.suppress(Exception):
            await app.shutdown()
        with contextlib.suppress(Exception):
            await server.close()
    return 0


def main() -> None:
    configure_logging(os.environ.get("RELAY_LOG_LEVEL", "INFO"))
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    channel = ControlChannel()
    code = asyncio.run(run(channel))
    # run() has already stopped the session and closed the server, SQLite and secrets.
    # Unblock and join the stdin reader so the interpreter can finalize normally
    # (atexit, buffered streams, GC) instead of skipping cleanup with os._exit.
    if channel.stop():
        logging.shutdown()
        sys.exit(code)
    # Fallback only if the reader could not be stopped (should not happen): every
    # resource above is already released; flush and exit without finalization.
    logger.warning("control reader did not stop; exiting without interpreter finalization")
    logging.shutdown()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
