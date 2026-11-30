"""The multi-user web backend: sign-in, origin, isolation, limits and cleanup (WP-06).

Runs the real server on loopback with the free scripted provider. No paid call, no key beyond
a fake string.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.typing import Origin

from relay_runtime.observability.redaction import NOISY_SECRET_LOGGERS
from relay_runtime.web import server as web_server
from relay_runtime.web.access import AccessControl, DailyBudget
from relay_runtime.web.config import ConfigError, WebConfig, load_config
from relay_runtime.web.server import WebServer
from tests.test_ws_server import Client

pytestmark = pytest.mark.integration

ORIGIN = Origin("https://relay.example")
CODES = {
    "ayse": "ayse-access-code-000001",
    "mehmet": "mehmet-access-code-0002",
    "can": "can-access-code-00000003",
}
INDEX = '<!doctype html><style data-csp-nonce></style><script src="/assets/a.js"></script>'


def _config(tmp_path: Path, **override: Any) -> WebConfig:
    static = tmp_path / "web"
    (static / "assets").mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text(INDEX, encoding="utf-8")
    (static / "assets" / "a.js").write_text("1", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside", encoding="utf-8")
    values: dict[str, Any] = {
        "users": CODES,
        "public_origin": str(ORIGIN),
        "data_dir": tmp_path / "data",
        "static_dir": static,
        "port": 18000,
        "allow_test_provider": True,
        "max_connections": 2,
    }
    return WebConfig(**(values | override))


@pytest.fixture
async def web(tmp_path: Path) -> AsyncIterator[tuple[WebServer, str]]:
    config = _config(tmp_path)
    object.__setattr__(config, "port", 0)  # any free port
    server = WebServer(config)
    port = await server.start()
    yield server, f"127.0.0.1:{port}"
    await server.close()


async def _login(address: str, code: str) -> dict[str, Any] | int:
    async with connect(f"ws://{address}/relay/login", origin=ORIGIN) as ws:
        await ws.send(json.dumps({"code": code}))
        try:
            return json.loads(await asyncio.wait_for(ws.recv(), 5))
        except ConnectionClosed:
            return int(ws.close_code or 0)


async def _user(address: str, name: str) -> Client:
    granted = await _login(address, CODES[name])
    assert isinstance(granted, dict)
    ws = await connect(f"ws://{address}/relay/ws", origin=ORIGIN)
    client = Client(ws)
    await client.send("auth", {"token": granted["token"]})
    await client.next_event("auth.ok")
    return client


async def _get(address: str, path: str, headers: str = "") -> tuple[int, str, bytes]:
    host, port = address.split(":")
    reader, writer = await asyncio.open_connection(host, int(port))
    writer.write(f"GET {path} HTTP/1.1\r\nHost: x\r\nConnection: close\r\n{headers}\r\n".encode())
    raw = await asyncio.wait_for(reader.read(), 5)
    writer.close()
    head, _, body = raw.partition(b"\r\n\r\n")
    return int(head.split()[1]), head.decode(), body


async def _start_session(client: Client) -> str:
    rid = await client.send(
        "session.start", {"provider_id": "fake-scripted", "model_id": "fake-scripted-v1"}
    )
    result = await client.result(rid)
    assert result["ok"], result
    return str(result["data"]["session_id"])


async def _add_task(client: Client, title: str) -> None:
    await _start_session(client)
    await client.send("session.input_text", {"text": f"görev ekle: {title}"})
    request = (await client.next_event("approval.requested"))["payload"]
    await client.send(
        "approval.respond",
        {
            "approval_id": request["approval_id"],
            "decision": "approve",
            "params_hash": request["params_hash"],
        },
    )
    await client.next_event("tool.completed", outcome="succeeded")


async def _titles(client: Client) -> list[str]:
    rid = await client.send("tasks.list")
    event = await client.next_event("tasks.snapshot")
    await client.result(rid)
    return [task["title"] for task in event["payload"]["tasks"]]


# ------------------------------------------------------------------ access
@pytest.mark.security
async def test_wrong_code_is_refused_and_attempts_are_limited(web: Any) -> None:
    _, address = web
    codes = [await _login(address, "x" * 24) for _ in range(5)]
    assert codes == [4401] * 5
    assert await _login(address, CODES["ayse"]) == web_server.CLOSE_RATE_LIMITED


@pytest.mark.security
async def test_only_the_configured_origin_may_open_a_socket(web: Any) -> None:
    _, address = web
    for origin in (Origin("https://evil.example"), None):
        for path in ("/relay/ws", "/relay/login"):
            with pytest.raises(InvalidStatus):
                await connect(f"ws://{address}{path}", origin=origin)
    with pytest.raises(InvalidStatus):
        await connect(f"ws://{address}/relay/ws?token=abc", origin=ORIGIN)


@pytest.mark.security
async def test_a_made_up_token_opens_nothing_and_signing_out_revokes(web: Any) -> None:
    server, address = web
    async with connect(f"ws://{address}/relay/ws", origin=ORIGIN) as ws:
        client = Client(ws)
        await client.send("auth", {"token": "0" * 64})
        with pytest.raises(ConnectionClosed):
            await asyncio.wait_for(ws.recv(), 5)
    assert server.users == {}
    granted = await _login(address, CODES["ayse"])
    assert isinstance(granted, dict)
    async with connect(f"ws://{address}/relay/login", origin=ORIGIN) as ws:
        await ws.send(json.dumps({"logout": granted["token"]}))
        with pytest.raises(ConnectionClosed):
            await asyncio.wait_for(ws.recv(), 5)
    assert server.access.user_for(granted["token"]) is None


def test_tokens_expire_and_are_bounded_per_user() -> None:
    now = [0.0]
    access = AccessControl({"a": "a" * 20}, ttl_s=10, clock=lambda: now[0])
    tokens = [access.login("a" * 20)[1] for _ in range(6)]  # type: ignore[index]
    assert access.user_for(tokens[0]) is None and access.user_for(tokens[-1]) == "a"
    now[0] = 11.0
    assert access.user_for(tokens[-1]) is None


# ------------------------------------------------------------------ isolation
@pytest.mark.security
async def test_users_never_see_each_others_tasks_or_events(web: Any) -> None:
    server, address = web
    first, second = await _user(address, "ayse"), await _user(address, "mehmet")
    await _add_task(first, "Ayse icin")
    await _add_task(second, "Mehmet icin")
    assert await _titles(first) == ["Ayse icin"]
    assert await _titles(second) == ["Mehmet icin"]
    seen = json.dumps(second.events)
    assert "Ayse icin" not in seen
    assert server.users["ayse"].app is not server.users["mehmet"].app
    await first.ws.close()
    await second.ws.close()
    for _ in range(200):
        if not server.users:
            break
        await asyncio.sleep(0.01)
    assert server.users == {}, "closing a connection releases that user's runtime"
    again = await _user(address, "ayse")
    assert await _titles(again) == ["Ayse icin"], "the user's own data survives"
    await again.ws.close()


@pytest.mark.security
async def test_an_approval_of_another_user_cannot_be_answered(web: Any) -> None:
    _, address = web
    first, second = await _user(address, "ayse"), await _user(address, "mehmet")
    await _start_session(first)
    await _start_session(second)
    await first.send("session.input_text", {"text": "görev ekle: gizli"})
    request = (await first.next_event("approval.requested"))["payload"]
    rid = await second.send(
        "approval.respond",
        {
            "approval_id": request["approval_id"],
            "decision": "approve",
            "params_hash": request["params_hash"],
        },
    )
    assert (await second.result(rid))["ok"] is False
    assert await _titles(second) == []
    await first.ws.close()
    await second.ws.close()


async def test_a_second_window_of_one_user_replaces_the_first(web: Any) -> None:
    server, address = web
    first = await _user(address, "ayse")
    second = await _user(address, "ayse")
    with pytest.raises(ConnectionClosed):
        while True:
            await asyncio.wait_for(first.ws.recv(), 5)
    assert first.ws.close_code == 4409 and list(server.users) == ["ayse"]
    assert await _titles(second) == []
    await second.ws.close()


async def test_the_connection_limit_holds(web: Any) -> None:
    _, address = web
    open_clients = [await _user(address, name) for name in ("ayse", "mehmet")]
    with pytest.raises((ConnectionClosed, AssertionError)):
        await _user(address, "can")
    for client in open_clients:
        await client.ws.close()


async def test_server_side_policy_keeps_emotion_off(web: Any) -> None:
    _, address = web
    client = await _user(address, "ayse")
    status = (await client.next_event("emotion.status"))["payload"]
    assert status["adaptive_blocked_reason"] == "DISABLED_BY_POLICY"
    rid = await client.send(
        "emotion.set_mode",
        {
            "mode": "visual_only",
            "consent_version": "emotion-consent-v2",
            "local_analysis_consent": True,
            "share_with_provider_consent": False,
        },
    )
    assert (await client.result(rid))["error_code"] == "EMOTION_MODE_BLOCKED"
    await client.ws.close()


async def test_an_idle_connection_is_closed(tmp_path: Path) -> None:
    config = _config(tmp_path, idle_timeout_s=1)
    object.__setattr__(config, "port", 0)
    server = WebServer(config)
    address = f"127.0.0.1:{await server.start()}"
    client = await _user(address, "ayse")
    with pytest.raises(ConnectionClosed):
        while True:
            await asyncio.wait_for(client.ws.recv(), 10)
    assert client.ws.close_code == web_server.CLOSE_IDLE
    await server.close()


# ------------------------------------------------------------------ paid limits and keys
def test_the_daily_budget_is_per_user_and_total_and_survives_restarts(tmp_path: Path) -> None:
    day = ["2026-12-01"]
    path = tmp_path / "budget.json"
    budget = DailyBudget(path, per_user=2, total=3, today=lambda: day[0])
    ayse, mehmet = budget.for_user("ayse"), budget.for_user("mehmet")
    ayse.consume()
    ayse.consume()
    assert (ayse.remaining(), mehmet.remaining()) == (0, 1)
    mehmet.consume()
    assert mehmet.remaining() == 0, "the total limit holds for everyone"
    reopened = DailyBudget(path, per_user=2, total=3, today=lambda: day[0])
    assert reopened.remaining("mehmet") == 0
    day[0] = "2026-12-02"
    assert reopened.remaining("ayse") == 2
    path.write_text("not json", encoding="utf-8")
    assert DailyBudget(path, per_user=2, total=3).remaining("ayse") == 0


@pytest.mark.security
async def test_the_key_stays_on_the_server_and_out_of_logs(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    key = "sk-test-only-not-a-real-key-000000000000"
    config = _config(tmp_path, openai_api_key=key, allow_live=True)
    object.__setattr__(config, "port", 0)
    caplog.set_level(logging.DEBUG)
    # As configure_logging does in the server: transports must never log frames.
    for name in NOISY_SECRET_LOGGERS:
        caplog.set_level(logging.WARNING, logger=name)
    server = WebServer(config)
    address = f"127.0.0.1:{await server.start()}"
    client = await _user(address, "ayse")
    rid = await client.send("catalog.get")
    catalog = (await client.next_event("catalog.snapshot"))["payload"]
    await client.result(rid)
    live = [p for p in catalog["providers"] if p["requires_api_key"]]
    assert live and all(p["selectable"] for p in live)
    assert live[0]["live_limits"]["remaining_live_sessions"] == config.live_per_user_per_day
    assert key not in json.dumps(catalog) + json.dumps(client.events)
    # A paid session cannot start without the per-session consent.
    rid = await client.send(
        "session.start", {"provider_id": live[0]["provider_id"], "model_id": live[0]["models"][0]}
    )
    assert (await client.result(rid))["error_code"] == "LIVE_CONSENT_REQUIRED"
    await client.ws.close()
    await server.close()
    log = caplog.text
    assert key not in log and CODES["ayse"] not in log


# ------------------------------------------------------------------ HTTP
@pytest.mark.security
async def test_the_page_carries_a_fresh_nonce_and_strict_headers(web: Any) -> None:
    _, address = web
    status, head, body = await _get(address, "/")
    _, head2, _ = await _get(address, "/garage")
    nonce = head.split("'nonce-")[1].split("'")[0]
    assert status == 200 and f'nonce="{nonce}"' in body.decode()
    assert nonce not in head2, "a new nonce for every page"
    assert "unsafe-inline" not in head and "unsafe-eval" not in head
    assert "frame-ancestors 'none'" in head and "nosniff" in head


@pytest.mark.security
@pytest.mark.parametrize(
    "path", ["/../secret.txt", "/assets/../../secret.txt", "/%2e%2e/secret.txt", "/missing.js"]
)
async def test_nothing_outside_the_ui_folder_is_served(web: Any, path: str) -> None:
    _, address = web
    status, _, body = await _get(address, path)
    assert b"outside" not in body and status in {200, 404}


async def test_health_says_nothing_private(web: Any) -> None:
    _, address = web
    status, _, body = await _get(address, "/healthz")
    assert status == 200 and set(json.loads(body)) == {"status", "version", "connected"}


@pytest.mark.security
async def test_the_vehicle_model_needs_a_signed_in_user(tmp_path: Path) -> None:
    folder = tmp_path / "vehicle"
    folder.mkdir()
    (folder / "vehicle.glb").write_bytes(b"glTF-bytes")
    (folder / "vehicle.json").write_text("{}", encoding="utf-8")
    config = _config(tmp_path, vehicle_dir=folder)
    object.__setattr__(config, "port", 0)
    server = WebServer(config)
    address = f"127.0.0.1:{await server.start()}"
    status, _, body = await _get(address, "/relay/vehicle/model")
    assert status == 401 and b"glTF" not in body
    granted = await _login(address, CODES["ayse"])
    assert isinstance(granted, dict)
    status, _, body = await _get(
        address, "/relay/vehicle/model", f"Authorization: Bearer {granted['token']}\r\n"
    )
    assert (status, body) == (200, b"glTF-bytes")
    await server.close()


# ------------------------------------------------------------------ configuration
@pytest.mark.parametrize(
    "env",
    [
        {},
        {"RELAY_WEB_USERS": "a:short", "RELAY_WEB_PUBLIC_ORIGIN": "https://x"},
        {"RELAY_WEB_USERS": "a:" + "c" * 20, "RELAY_WEB_PUBLIC_ORIGIN": "http://relay.example"},
        {"RELAY_WEB_USERS": "a:" + "c" * 20, "RELAY_WEB_PUBLIC_ORIGIN": "https://x/path"},
        {
            "RELAY_WEB_USERS": "a:" + "c" * 20,
            "RELAY_WEB_PUBLIC_ORIGIN": "https://x",
            "RELAY_WEB_ALLOW_LIVE": "1",
        },
        {"RELAY_WEB_USERS": f"a:{'c' * 20},b:{'c' * 20}", "RELAY_WEB_PUBLIC_ORIGIN": "https://x"},
    ],
)
def test_unsafe_configuration_is_refused(env: dict[str, str]) -> None:
    with pytest.raises(ConfigError):
        load_config(env)


def test_paid_use_and_the_test_provider_are_off_by_default() -> None:
    config = load_config(
        {"RELAY_WEB_USERS": "a:" + "c" * 20, "RELAY_WEB_PUBLIC_ORIGIN": "https://x"}
    )
    assert not config.allow_live and not config.allow_test_provider
    assert "cccc" not in repr(config)
