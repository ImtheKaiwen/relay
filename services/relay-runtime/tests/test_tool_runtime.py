"""Agent tool/policy/approval pipeline with the real kaiwen-agent ToolExecutor."""

from __future__ import annotations

import asyncio

import pytest

from relay_runtime.agent.tool_runtime import RelayToolRuntime, ToolCallRequest
from relay_runtime.approvals.gate import InteractiveApprovalGate
from relay_runtime.contracts.envelope import ErrorCode
from relay_runtime.storage.tasks_repository import TasksRepository

from .conftest import EventSink


def _req(call_id: str = "call-1", name: str = "tasks.add", **args: object) -> ToolCallRequest:
    arguments = dict(args) or {"title": "Renault sunumunu hazırla"}
    return ToolCallRequest("ses-1", 1, call_id, name, arguments)


async def _wait_pending(sink: EventSink, count: int = 1) -> None:
    for _ in range(200):
        if len(sink.of("approval.requested")) >= count:
            return
        await asyncio.sleep(0.005)
    raise AssertionError("approval was not requested")


async def test_tasks_add_requires_approval_and_writes_once(
    repo: TasksRepository, sink: EventSink
) -> None:
    gate = InteractiveApprovalGate(sink)
    runtime = RelayToolRuntime(repository=repo, approval_gate=gate)
    task = asyncio.create_task(runtime.execute(_req()))
    await _wait_pending(sink)
    assert await repo.count() == 0, "no side effect before approval"
    requested = sink.of("approval.requested")[0].payload
    assert requested["action"] == "tasks.add"
    assert requested["target"] == {"title": "Renault sunumunu hazırla"}
    outcome = gate.resolve(
        approval_id=requested["approval_id"],
        decision="approve",
        params_hash_echo=requested["params_hash"],
        session_id="ses-1",
    )
    assert outcome.ok
    result = await task
    assert result.outcome == "succeeded"
    assert result.public_result["task"]["title"] == "Renault sunumunu hazırla"
    assert await repo.count() == 1
    assert sink.of("approval.resolved")[0].payload["status"] == "approved"


@pytest.mark.security
async def test_denied_approval_has_zero_side_effects(
    repo: TasksRepository, sink: EventSink
) -> None:
    gate = InteractiveApprovalGate(sink)
    runtime = RelayToolRuntime(repository=repo, approval_gate=gate)
    for index in range(10):
        task = asyncio.create_task(runtime.execute(_req(call_id=f"call-{index}")))
        await _wait_pending(sink, index + 1)
        requested = sink.of("approval.requested")[index].payload
        gate.resolve(
            approval_id=requested["approval_id"],
            decision="deny",
            params_hash_echo=requested["params_hash"],
            session_id="ses-1",
        )
        result = await task
        assert result.outcome == "denied"
        assert result.error_code is ErrorCode.TOOL_DENIED
    assert await repo.count() == 0


@pytest.mark.security
async def test_expired_approval_has_zero_side_effects(
    repo: TasksRepository, sink: EventSink
) -> None:
    gate = InteractiveApprovalGate(sink, ttl_seconds=0.05)
    runtime = RelayToolRuntime(repository=repo, approval_gate=gate)
    result = await runtime.execute(_req())
    assert result.outcome == "denied"
    assert sink.of("approval.resolved")[0].payload["status"] == "expired"
    assert await repo.count() == 0


@pytest.mark.security
async def test_unknown_tool_is_rejected_without_execution(
    repo: TasksRepository, sink: EventSink
) -> None:
    gate = InteractiveApprovalGate(sink)
    runtime = RelayToolRuntime(repository=repo, approval_gate=gate)
    result = await runtime.execute(_req(name="system.shell.run", command="del C:\\"))
    assert result.outcome == "denied"
    assert result.error_code is ErrorCode.TOOL_UNKNOWN
    assert sink.events == []


@pytest.mark.security
async def test_invalid_arguments_are_rejected_before_approval(
    repo: TasksRepository, sink: EventSink
) -> None:
    gate = InteractiveApprovalGate(sink)
    runtime = RelayToolRuntime(repository=repo, approval_gate=gate)
    # Extra field + naive datetime: both rejected by the strict input model.
    result = await runtime.execute(_req(title="x", owner_id="someone-else"))
    assert result.error_code is ErrorCode.TOOL_INVALID_ARGUMENTS
    result = await runtime.execute(_req(call_id="c2", title="x", due_at="2026-11-24T10:00:00"))
    assert result.error_code is ErrorCode.TOOL_INVALID_ARGUMENTS
    assert sink.events == []
    assert await repo.count() == 0


async def test_tasks_list_is_read_only_and_needs_no_approval(
    repo: TasksRepository, sink: EventSink
) -> None:
    await repo.add(
        owner_id="relay-local-user", title="Mevcut", notes=None, due_at=None, idempotency_key="k"
    )
    gate = InteractiveApprovalGate(sink)
    runtime = RelayToolRuntime(repository=repo, approval_gate=gate)
    result = await runtime.execute(_req(name="tasks.list", status="open"))
    assert result.outcome == "succeeded"
    assert result.public_result["count"] == 1
    assert sink.events == []


@pytest.mark.security
async def test_replayed_call_needs_fresh_approval_and_never_duplicates(
    repo: TasksRepository, sink: EventSink
) -> None:
    gate = InteractiveApprovalGate(sink)
    runtime = RelayToolRuntime(repository=repo, approval_gate=gate)
    approval_ids: list[str] = []
    for attempt in range(2):
        task = asyncio.create_task(runtime.execute(_req(call_id="same-call")))
        await _wait_pending(sink, attempt + 1)
        requested = sink.of("approval.requested")[attempt].payload
        approval_ids.append(requested["approval_id"])
        if attempt == 1:
            # The first (consumed) approval cannot authorise the replayed call.
            replay = gate.resolve(
                approval_id=approval_ids[0],
                decision="approve",
                params_hash_echo=requested["params_hash"],
                session_id="ses-1",
            )
            assert replay.error is ErrorCode.APPROVAL_NOT_PENDING
        gate.resolve(
            approval_id=requested["approval_id"],
            decision="approve",
            params_hash_echo=requested["params_hash"],
            session_id="ses-1",
        )
        result = await task
        assert result.outcome == "succeeded"
    assert approval_ids[0] != approval_ids[1]
    assert await repo.count() == 1, "idempotency: same call id never writes twice"
