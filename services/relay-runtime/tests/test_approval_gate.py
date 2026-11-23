"""Approval binding, replay and expiry rules (03 §7, 07 §6.1)."""

from __future__ import annotations

import asyncio

import pytest
from kaiwen_agent import AgentContext, ApprovalRequest

from relay_runtime.approvals.gate import InteractiveApprovalGate, params_hash
from relay_runtime.contracts.envelope import ErrorCode

from .conftest import EventSink

pytestmark = pytest.mark.security


def _request(call_id: str = "call-a", **arguments: object) -> ApprovalRequest:
    args = dict(arguments) or {"title": "A"}
    return ApprovalRequest(
        tool_name="tasks.add",
        call_id=call_id,
        arguments=args,
        side_effect="reversible",
        arguments_checksum=params_hash(args),
    )


def _context(session: str = "ses-1", turn: int = 1) -> AgentContext:
    return AgentContext(session_id=session, metadata={"turn_id": turn})


async def _pending(sink: EventSink, index: int = 0) -> dict[str, object]:
    for _ in range(200):
        requested = sink.of("approval.requested")
        if len(requested) > index:
            return requested[index].payload
        await asyncio.sleep(0.002)
    raise AssertionError("no approval requested")


async def test_wrong_session_cannot_resolve(sink: EventSink) -> None:
    gate = InteractiveApprovalGate(sink, ttl_seconds=0.3)
    task = asyncio.create_task(gate.approve(_request(), _context()))
    payload = await _pending(sink)
    outcome = gate.resolve(
        approval_id=str(payload["approval_id"]),
        decision="approve",
        params_hash_echo=str(payload["params_hash"]),
        session_id="ses-OTHER",
    )
    assert outcome.error is ErrorCode.APPROVAL_BINDING_MISMATCH
    assert await task is False  # expires: the misdirected approve never counted


async def test_parameter_hash_mismatch_is_rejected(sink: EventSink) -> None:
    gate = InteractiveApprovalGate(sink, ttl_seconds=0.3)
    task = asyncio.create_task(gate.approve(_request(), _context()))
    payload = await _pending(sink)
    outcome = gate.resolve(
        approval_id=str(payload["approval_id"]),
        decision="approve",
        params_hash_echo=params_hash({"title": "B"}),  # user saw different params
        session_id="ses-1",
    )
    assert outcome.error is ErrorCode.APPROVAL_BINDING_MISMATCH
    assert await task is False


async def test_checksum_tampering_refused_before_prompt(sink: EventSink) -> None:
    gate = InteractiveApprovalGate(sink)
    request = ApprovalRequest(
        tool_name="tasks.add",
        call_id="c",
        arguments={"title": "A"},
        side_effect="reversible",
        arguments_checksum=params_hash({"title": "different"}),
    )
    assert await gate.approve(request, _context()) is False
    assert sink.events == []


async def test_missing_turn_binding_refused(sink: EventSink) -> None:
    gate = InteractiveApprovalGate(sink)
    assert await gate.approve(_request(), AgentContext(session_id="ses-1")) is False
    assert sink.events == []


async def test_approval_is_single_use(sink: EventSink) -> None:
    gate = InteractiveApprovalGate(sink)
    task = asyncio.create_task(gate.approve(_request(), _context()))
    payload = await _pending(sink)
    kwargs = {
        "approval_id": str(payload["approval_id"]),
        "decision": "approve",
        "params_hash_echo": str(payload["params_hash"]),
        "session_id": "ses-1",
    }
    assert gate.resolve(**kwargs).ok
    assert await task is True
    second = gate.resolve(**kwargs)
    assert second.error is ErrorCode.APPROVAL_NOT_PENDING


async def test_approval_for_a_cannot_authorize_b(sink: EventSink) -> None:
    gate = InteractiveApprovalGate(sink, ttl_seconds=0.3)
    task_a = asyncio.create_task(gate.approve(_request("call-a"), _context()))
    payload_a = await _pending(sink, 0)
    task_b = asyncio.create_task(gate.approve(_request("call-b", title="B"), _context()))
    payload_b = await _pending(sink, 1)
    # Use A's id with B's hash: binding mismatch, nothing consumed.
    wrong = gate.resolve(
        approval_id=str(payload_a["approval_id"]),
        decision="approve",
        params_hash_echo=str(payload_b["params_hash"]),
        session_id="ses-1",
    )
    assert wrong.error is ErrorCode.APPROVAL_BINDING_MISMATCH
    assert await task_a is False
    assert await task_b is False


async def test_expired_decision_is_rejected(sink: EventSink) -> None:
    now = [0.0]
    gate = InteractiveApprovalGate(sink, ttl_seconds=5, clock=lambda: now[0])
    task = asyncio.create_task(gate.approve(_request(), _context()))
    payload = await _pending(sink)
    now[0] = 10.0
    outcome = gate.resolve(
        approval_id=str(payload["approval_id"]),
        decision="approve",
        params_hash_echo=str(payload["params_hash"]),
        session_id="ses-1",
    )
    assert outcome.error is ErrorCode.APPROVAL_EXPIRED
    assert await task is False
    assert sink.of("approval.resolved")[0].payload["status"] == "expired"


async def test_session_stop_and_barge_in_cancel_pending(sink: EventSink) -> None:
    gate = InteractiveApprovalGate(sink)
    old_turn = asyncio.create_task(gate.approve(_request("c1"), _context(turn=1)))
    await _pending(sink, 0)
    new_turn = asyncio.create_task(gate.approve(_request("c2"), _context(turn=2)))
    await _pending(sink, 1)
    assert gate.cancel_turns_before("ses-1", 2) == 1
    assert await old_turn is False
    assert gate.cancel_session("ses-1") == 1
    assert await new_turn is False
    statuses = [e.payload["status"] for e in sink.of("approval.resolved")]
    assert statuses == ["cancelled", "cancelled"]
