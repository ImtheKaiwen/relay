"""WP-04.3: voice -> Gateway -> Agent -> approval -> SQLite -> UI, with the stage trace.

Real: kaiwen-gateway OpenAI Realtime adapter (over a loopback mock socket), Relay LiveSession,
kaiwen-agent ToolExecutor + approval gate, SQLite. Mocked: only the OpenAI server (no key, no cost).

The mock server *scripts* what the model would call. Whether the real model turns a Turkish
sentence into that call is the one thing a free test cannot prove (see CHANGES.md, WP-04.3).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from relay_runtime.providers.catalog import ProviderCatalog
from relay_runtime.providers.openai_gateway import (
    ASSISTANT_INSTRUCTIONS,
    ASSISTANT_INSTRUCTIONS_NO_TOOLS,
    OPENAI_GPT_LIVE_DESCRIPTOR,
    OPENAI_GPT_LIVE_PROVIDER_ID,
    OPENAI_REALTIME_DESCRIPTOR,
)
from tests.mock_openai import MockRealtimeServer, ToolScript
from tests.test_gateway_live_integration import (
    FAKE_KEY,
    _make,
    _teardown,
    _wait_for_update,
    _wait_server,
)


@pytest.fixture
async def server() -> AsyncIterator[MockRealtimeServer]:
    srv = MockRealtimeServer()
    await srv.start()
    yield srv
    await srv.close()


# Titles a model derives from the four spoken regression commands (the model's job, scripted here).
ADD_COMMANDS = [
    ("Su içmek istiyorum, yapılacaklara ekle.", "Su içmek"),
    ("Yapılacaklarıma su içmeyi ekle.", "Su içmek"),
    ("Su içmek adlı bir görev oluştur.", "Su içmek"),
]


def _stages(h) -> list[str]:  # type: ignore[no-untyped-def]
    return [p["stage"] for p in h.of("tool.stage")]


@pytest.mark.integration
@pytest.mark.parametrize(("spoken", "title"), ADD_COMMANDS)
async def test_add_command_needs_approval_then_persists_snapshots_and_reports_in_order(
    tmp_path: Path,
    server: MockRealtimeServer,
    spoken: str,
    title: str,
) -> None:
    server.tool = ToolScript(arguments=json.dumps({"title": title}))
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        requested = await h.wait_for("approval.requested")
        assert requested["target"] == {"title": title}  # the user approves the exact title
        assert await h.repo.count() == 0, "nothing is written before approval"
        h.approve(requested)
        completed = await h.wait_for("tool.completed")
        assert completed["outcome"] == "succeeded"
        # Runtime pushes the persisted list itself: no UI round trip is needed.
        snapshot = await h.wait_for("tasks.snapshot")
        assert [t["title"] for t in snapshot["tasks"]] == [title]
        assert await h.repo.count() == 1
        await _wait_server(server, "conversation.item.create")
        output = json.loads(server.of("conversation.item.create")[0]["item"]["output"])
        assert output["ok"] is True and output["created"] is True
        assert output["task"]["title"] == title
        async with asyncio.timeout(5):
            while "result_sent" not in _stages(h):
                await asyncio.sleep(0.01)
        assert _stages(h) == [
            "received",
            "executed_succeeded",
            "tasks_snapshot_sent",
            "result_sent",
        ]
        # The trace never carries the title, arguments or any key.
        blob = json.dumps(h.of("tool.stage"))
        assert title not in blob and FAKE_KEY not in blob
    finally:
        await _teardown(h)


@pytest.mark.integration
async def test_denied_add_writes_nothing_sends_no_snapshot_and_the_trace_says_so(
    tmp_path: Path,
    server: MockRealtimeServer,
) -> None:
    server.tool = ToolScript(arguments=json.dumps({"title": "Su içmek"}))
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        h.approve(await h.wait_for("approval.requested"), decision="deny")
        await h.wait_for("tool.completed")
        await _wait_server(server, "conversation.item.create")
        output = json.loads(server.of("conversation.item.create")[0]["item"]["output"])
        assert output["ok"] is False and output["error_code"] == "TOOL_DENIED"
        assert await h.repo.count() == 0
        assert h.of("tasks.snapshot") == []
        assert "executed_denied" in _stages(h) and "tasks_snapshot_sent" not in _stages(h)
    finally:
        await _teardown(h)


@pytest.mark.integration
async def test_show_tasks_needs_no_approval_and_returns_the_saved_list(
    tmp_path: Path,
    server: MockRealtimeServer,
) -> None:
    server.tool = ToolScript(name="tasks_list", arguments="{}")
    h = await _make(tmp_path, server)
    try:
        await h.repo.add(
            owner_id="relay-local-user",
            title="Su içmek",
            notes=None,
            due_at=None,
            idempotency_key="seed",
        )
        await h.speak()
        await h.wait_for("tool.completed")
        assert h.of("approval.requested") == []
        await _wait_server(server, "conversation.item.create")
        output = json.loads(server.of("conversation.item.create")[0]["item"]["output"])
        assert output["ok"] is True and [t["title"] for t in output["tasks"]] == ["Su içmek"]
    finally:
        await _teardown(h)


@pytest.mark.integration
async def test_tools_and_turkish_guidance_reach_openai_in_the_session_update(
    tmp_path: Path,
    server: MockRealtimeServer,
) -> None:
    h = await _make(tmp_path, server)
    try:
        await h.speak()
        session = (await _wait_for_update(server))["session"]
        by_name = {t["name"]: t for t in session["tools"]}
        assert set(by_name) == {"tasks_add", "tasks_list"}
        assert "yapılacaklar" in by_name["tasks_add"]["description"]
        assert "title" in by_name["tasks_add"]["parameters"]["properties"]
        assert "tasks_add" in session["instructions"] == ASSISTANT_INSTRUCTIONS
    finally:
        await _teardown(h)


def test_gpt_live_is_toolless_says_so_and_never_declares_tools() -> None:
    assert OPENAI_REALTIME_DESCRIPTOR.capabilities.tool_calling is True
    assert OPENAI_GPT_LIVE_DESCRIPTOR.capabilities.tool_calling is False
    assert (
        "YOK" in ASSISTANT_INSTRUCTIONS_NO_TOOLS
        and "gpt-realtime" in ASSISTANT_INSTRUCTIONS_NO_TOOLS
    )
    catalog = ProviderCatalog(
        allow_live=True, get_api_key=lambda: FAKE_KEY, tool_schemas=lambda: [{"name": "x"}]
    )
    caps = {
        e["provider_id"]: e["capabilities"]["tool_calling"] for e in catalog.snapshot()["providers"]
    }
    assert caps[OPENAI_GPT_LIVE_PROVIDER_ID] is False
