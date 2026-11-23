"""Cross-language contract fixtures: JSON Schema <-> Python models <-> real runtime output."""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from websockets.asyncio.client import connect

from relay_runtime.composition.root import RuntimeApp, RuntimeOptions
from relay_runtime.contracts.envelope import ContractError, parse_command
from relay_runtime.ipc import control
from relay_runtime.ipc.ws_server import RuntimeWsServer

CONTRACTS = Path(__file__).resolve().parents[3] / "packages" / "contracts"
SCHEMAS = CONTRACTS / "schemas" / "v1"
FIXTURES = CONTRACTS / "fixtures" / "v1"


def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _fixtures(kind: str, validity: str) -> list[Path]:
    files = sorted((FIXTURES / kind / validity).glob("*.json"))
    assert files, f"no fixtures in {kind}/{validity}"
    return files


@pytest.mark.parametrize("path", _fixtures("commands", "valid"), ids=lambda p: p.stem)
def test_valid_commands(path: Path) -> None:
    raw = path.read_text(encoding="utf-8")
    assert _validator("command").is_valid(json.loads(raw))
    parse_command(raw)  # pydantic model agrees


@pytest.mark.parametrize("path", _fixtures("commands", "invalid"), ids=lambda p: p.stem)
def test_invalid_commands(path: Path) -> None:
    raw = path.read_text(encoding="utf-8")
    assert not _validator("command").is_valid(json.loads(raw))
    with pytest.raises(ContractError):
        parse_command(raw)


@pytest.mark.parametrize("path", _fixtures("events", "valid"), ids=lambda p: p.stem)
def test_valid_events(path: Path) -> None:
    errors = list(_validator("event").iter_errors(json.loads(path.read_text(encoding="utf-8"))))
    assert errors == []


@pytest.mark.parametrize("path", _fixtures("events", "invalid"), ids=lambda p: p.stem)
def test_invalid_events(path: Path) -> None:
    assert not _validator("event").is_valid(json.loads(path.read_text(encoding="utf-8")))


HOST_TO_RUNTIME = {"bootstrap", "health", "shutdown", "credential.set", "credential.clear"}


@pytest.mark.parametrize("path", _fixtures("control", "valid"), ids=lambda p: p.stem)
def test_valid_control(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert _validator("control").is_valid(data)
    if data["type"] == "bootstrap":
        control.parse_bootstrap(json.dumps(data).encode())
    elif data["type"] in HOST_TO_RUNTIME:
        control.parse_command(json.dumps(data).encode())


@pytest.mark.parametrize("path", _fixtures("control", "invalid"), ids=lambda p: p.stem)
def test_invalid_control(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert not _validator("control").is_valid(data)
    with pytest.raises(control.ValidationError):
        if data["type"] == "bootstrap":
            control.parse_bootstrap(json.dumps(data).encode())
        else:
            control.parse_command(json.dumps(data).encode())


@pytest.mark.integration
async def test_every_event_emitted_by_the_runtime_matches_the_schema(tmp_path: Path) -> None:
    """Drives a full fake-provider session and validates *actual* runtime output."""
    validator = _validator("event")
    token = secrets.token_hex(32)
    app = RuntimeApp(RuntimeOptions(data_dir=tmp_path, emotion_dev_preview=True))
    server = RuntimeWsServer(
        token=token, handler=app, allowed_origins=frozenset({"http://tauri.localhost"})
    )
    await server.start()
    seen: list[dict[str, Any]] = []
    try:
        async with connect(
            f"ws://127.0.0.1:{server.port}/",
            origin="http://tauri.localhost",  # type: ignore[arg-type]
        ) as ws:
            counter = 0

            async def send(kind: str, payload: dict[str, Any] | None = None) -> None:
                nonlocal counter
                counter += 1
                await ws.send(
                    json.dumps(
                        {
                            "schema_version": "1.0",
                            "request_id": f"r{counter}",
                            "type": kind,
                            "payload": payload or {},
                        }
                    )
                )

            async def until(kind: str) -> dict[str, Any]:
                while True:
                    raw = await ws.recv()
                    if isinstance(raw, bytes):
                        continue
                    event = json.loads(raw)
                    seen.append(event)
                    if event["type"] == kind:
                        return event

            await send("auth", {"token": token})
            await until("auth.ok")
            await send("catalog.get")
            await until("catalog.snapshot")
            await send(
                "emotion.set_mode",
                {
                    "mode": "visual_only",
                    "consent_version": "emotion-consent-v1",
                    "local_analysis_consent": True,
                    "share_with_provider_consent": False,
                },
            )
            await send(
                "session.start", {"provider_id": "fake-scripted", "model_id": "fake-scripted-v1"}
            )
            await until("session.state")
            await send("session.input_text", {"text": "ekle: Şema testi"})
            approval = (await until("approval.requested"))["payload"]
            await send(
                "approval.respond",
                {
                    "approval_id": approval["approval_id"],
                    "decision": "deny",
                    "params_hash": approval["params_hash"],
                },
            )
            await until("tool.completed")
            await send("session.input_text", {"text": "listele"})
            await until("tool.completed")
            await send("tasks.list")
            await until("tasks.snapshot")
            await send("session.interrupt")
            await send("session.stop")
            await until("command.result")
            await send("tasks.list", {"bogus": 1})
            await until("command.result")
    finally:
        await app.shutdown()
        await server.close()
    kinds = {e["type"] for e in seen}
    assert {"auth.ok", "approval.requested", "approval.resolved", "tool.completed"} <= kinds
    for event in seen:
        errors = [e.message for e in validator.iter_errors(event)]
        assert errors == [], (event["type"], errors)
