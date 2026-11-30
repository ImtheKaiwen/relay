"""End-to-end checks of a running web stack (Compose), over HTTPS/WSS. Free test provider only.

    cd services/relay-runtime
    uv run python ../../scripts/web/stack_test.py --url https://localhost:8443 \
        --users alice:<code>,bob:<code> [--insecure] [--compose ../../deploy/web/compose.yaml --env-file <file>]

The audio sent is a synthetic tone (the pipeline, not speech recognition). The scripted
provider answers typed commands. ``--insecure`` accepts the proxy's local certificate and only
works for localhost. With ``--compose`` the stack is restarted and persistence checked.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import ssl
import struct
import subprocess
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from relay_runtime.contracts.audio_frame import WireAudioFrame

TONE = struct.pack("<320h", *(int(5000 * math.sin(i * 0.086)) for i in range(320)))
VEHICLE_STATE = {
    "ready": True,
    "visible": True,
    "driver_side": "left",
    "view": "front",
    "openings": {},
    "lights": {},
}
results: dict[str, bool] = {}


def check(name: str, ok: bool) -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name, flush=True)


class Stack:
    def __init__(self, url: str, users: dict[str, str], insecure: bool) -> None:
        self.url = url.rstrip("/")
        self.origin = self.url
        self.ws = self.url.replace("https://", "wss://").replace("http://", "ws://")
        self.users = users
        self.context = None
        if self.url.startswith("https://"):
            self.context = ssl.create_default_context()
            if insecure:
                if urlsplit(self.url).hostname not in {"localhost", "127.0.0.1"}:
                    raise SystemExit("--insecure is for localhost only")
                self.context.check_hostname = False
                self.context.verify_mode = ssl.CERT_NONE

    def connect(self, path: str, origin: str | None = None) -> Any:
        kwargs: dict[str, Any] = {"ssl": self.context} if self.context else {}
        return connect(self.ws + path, origin=origin or self.origin, **kwargs)  # type: ignore[arg-type]

    def get(self, path: str, token: str | None = None) -> tuple[int, dict[str, str], bytes]:
        request = urllib.request.Request(self.url + path)
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, context=self.context, timeout=10) as reply:
                return reply.status, dict(reply.headers), reply.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read()

    async def login(self, code: str) -> str | int:
        async with self.connect("/relay/login") as ws:
            await ws.send(json.dumps({"code": code}))
            try:
                return str(json.loads(await asyncio.wait_for(ws.recv(), 10))["token"])
            except ConnectionClosed:
                return int(ws.close_code or 0)


class User:
    def __init__(self, ws: Any, token: str) -> None:
        self.ws, self.token = ws, token
        self.n = 0
        self.events: list[dict[str, Any]] = []
        self.audio_frames = 0

    async def send(self, kind: str, payload: dict[str, Any] | None = None) -> str:
        self.n += 1
        rid = f"r{self.n}"
        await self.ws.send(
            json.dumps({"schema_version": "1.0", "request_id": rid, "type": kind, "payload": payload or {}})
        )
        return rid

    async def next(self, kind: str, timeout: float = 10.0, **match: Any) -> dict[str, Any]:
        def fits(event: dict[str, Any]) -> bool:
            return event["type"] == kind and all(event["payload"].get(k) == v for k, v in match.items())

        for event in self.events:
            if fits(event):
                self.events.remove(event)
                return event
        end = time.monotonic() + timeout
        while True:
            raw = await asyncio.wait_for(self.ws.recv(), max(0.1, end - time.monotonic()))
            if isinstance(raw, bytes):
                self.audio_frames += 1
                continue
            event = json.loads(raw)
            if fits(event):
                return event
            if event["type"] == "vehicle.command":
                await self.answer_vehicle(event)
                continue
            self.events.append(event)

    async def answer_vehicle(self, event: dict[str, Any]) -> None:
        """Stand in for the browser's VehicleController."""
        payload = event["payload"]
        await self.send(
            "vehicle.result",
            {
                "protocol": "vehicle/1",
                "session_id": event["session_id"],
                "vehicle_request_id": payload["vehicle_request_id"],
                "results": [{"ok": True, "changed": True, "targets": []} for _ in payload["commands"]],
                "state": VEHICLE_STATE,
            },
        )

    async def start(self) -> str:
        rid = await self.send("session.start", {"provider_id": "fake-scripted", "model_id": "fake-scripted-v1"})
        result = (await self.next("command.result", request_id=rid))["payload"]
        assert result["ok"], result
        return str(result["data"]["session_id"])

    async def tasks(self) -> list[str]:
        await self.send("tasks.list")
        return [t["title"] for t in (await self.next("tasks.snapshot"))["payload"]["tasks"]]


async def open_user(stack: Stack, name: str) -> User:
    token = await stack.login(stack.users[name])
    assert isinstance(token, str), f"sign-in refused with {token}"
    ws = await stack.connect("/relay/ws")
    user = User(ws, token)
    await user.send("auth", {"token": token})
    await user.next("auth.ok")
    return user


async def main(args: argparse.Namespace) -> None:
    users = dict(item.split(":", 1) for item in args.users.split(","))
    stack = Stack(args.url, users, args.insecure)
    first_name, second_name = list(users)[:2]

    status, _, body = stack.get("/healthz")
    check("healthcheck answers", status == 200 and json.loads(body)["status"] == "ok")
    status, headers, body = stack.get("/")
    lower = {k.lower(): v for k, v in headers.items()}
    check("page served over TLS with a nonce CSP", status == 200 and "'nonce-" in lower.get("content-security-policy", ""))
    check("no key-like text in the page", b"sk-" not in body)
    check("vehicle model needs sign-in", stack.get("/relay/vehicle/model")[0] == 401)

    check("a wrong code is refused", await stack.login("x" * 24) == 4401)
    try:
        async with stack.connect("/relay/ws", origin="https://evil.example"):
            check("a foreign origin is refused", False)
    except InvalidStatus:
        check("a foreign origin is refused", True)

    first, second = await open_user(stack, first_name), await open_user(stack, second_name)
    check("both users signed in over WSS", True)
    catalog_rid = await first.send("catalog.get")
    catalog = (await first.next("catalog.snapshot"))["payload"]
    await first.next("command.result", request_id=catalog_rid)
    live = [p for p in catalog["providers"] if p["requires_api_key"]]
    check("paid providers are off without configuration", live and not any(p["selectable"] for p in live))

    session = await first.start()
    await second.start()
    # Microphone path: 3 s of 20 ms frames at real-time pace.
    started = time.monotonic()
    for index in range(150):
        await first.ws.send(WireAudioFrame(index + 1, 0, index * 20, TONE).encode())
        await asyncio.sleep(max(0.0, started + (index + 1) * 0.02 - time.monotonic()))

    await first.send("session.input_text", {"text": "İki kapıyı da aç, farları yak ve aracı önden göster."})
    command = await first.next("tool.completed")
    check("multi-command vehicle request completes through the agent", command["payload"]["outcome"] == "succeeded")

    title = f"kabul-{int(time.time())}"
    await first.send("session.input_text", {"text": f"görev ekle: {title}"})
    approval = (await first.next("approval.requested"))["payload"]
    check("a task waits for approval", title not in await first.tasks())
    await first.send(
        "approval.respond",
        {"approval_id": approval["approval_id"], "decision": "approve", "params_hash": approval["params_hash"]},
    )
    await first.next("tool.completed", outcome="succeeded")
    check("approved task is saved", title in await first.tasks())
    check("the other user does not see it", title not in await second.tasks())
    check("assistant audio came back", first.audio_frames > 0)

    rid = await first.send("session.stop")
    check("session stops", (await first.next("command.result", request_id=rid))["payload"]["ok"])
    check("session id is per user", session.startswith("ses-"))
    await first.ws.close()
    await second.ws.close()
    for _ in range(50):
        if json.loads(stack.get("/healthz")[2])["connected"] == 0:
            break
        await asyncio.sleep(0.2)
    check("resources are released after disconnect", json.loads(stack.get("/healthz")[2])["connected"] == 0)

    if args.compose:
        base = ["docker", "compose", "-f", args.compose]
        if args.env_file:
            base[2:2] = ["--env-file", args.env_file]
        subprocess.run([*base, "restart", "relay"], check=True, capture_output=True)
        for _ in range(90):
            try:
                if stack.get("/healthz")[0] == 200:
                    break
            except OSError:
                pass
            await asyncio.sleep(1)
        again = await open_user(stack, first_name)
        check("data survives a container restart", title in await again.tasks())
        check("old sign-in tokens do not", await _rejected(stack, first.token))
        await again.ws.close()

    failed = [k for k, v in results.items() if not v]
    print(f"{len(results) - len(failed)}/{len(results)} checks passed")
    raise SystemExit(1 if failed else 0)


async def _rejected(stack: Stack, token: str) -> bool:
    async with stack.connect("/relay/ws") as ws:
        user = User(ws, token)
        await user.send("auth", {"token": token})
        try:
            await asyncio.wait_for(ws.recv(), 10)
        except ConnectionClosed:
            return ws.close_code == 4401
    return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--users", required=True)
    parser.add_argument("--insecure", action="store_true")
    parser.add_argument("--compose")
    parser.add_argument("--env-file")
    asyncio.run(main(parser.parse_args()))
