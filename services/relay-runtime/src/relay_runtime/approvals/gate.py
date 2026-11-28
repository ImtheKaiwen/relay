"""Interactive, one-time approval gate (03 §7, 04 §6, AGENTS.md "Onay koruması").

Implements kaiwen-agent's public ``ApprovalGate`` protocol, so the Agent's
``ToolExecutor`` stays the single authority that decides *whether* approval is
needed; this gate only collects the user's decision. Every pending approval is
bound to ``session_id`` + ``turn_id`` + ``call_id`` + tool + canonical
parameter hash + expiry. A decision is consumed exactly once; deny, expiry,
cancellation and binding mismatches all resolve to "not approved", which the
executor turns into ``ApprovalDeniedError`` before any side effect.
"""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from hashlib import sha256
from typing import Any

from kaiwen_agent import AgentContext, ApprovalRequest

from relay_runtime.contracts.envelope import ErrorCode
from relay_runtime.tools.tasks import summarize_call

logger = logging.getLogger(__name__)

DEFAULT_TTL_SECONDS = 60.0
_RESOLVED_MEMORY = 512


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


def params_hash(arguments: dict[str, Any]) -> str:
    """Same canonicalisation as kaiwen-agent's ``arguments_checksum``."""
    encoded = json.dumps(arguments, sort_keys=True, separators=(",", ":"), default=str)
    return sha256(encoded.encode()).hexdigest()


@dataclass(slots=True)
class PendingApproval:
    approval_id: str
    session_id: str
    turn_id: int
    call_id: str
    tool_name: str
    params_hash: str
    prompt_key: str
    target: dict[str, Any]
    expires_at_monotonic: float
    expires_at_utc: str
    future: asyncio.Future[ApprovalStatus] = field(repr=False)

    def requested_payload(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "call_id": self.call_id,
            "action": self.tool_name,
            "target": self.target,
            "params_hash": self.params_hash,
            "expires_at": self.expires_at_utc,
            "prompt_key": self.prompt_key,
            "scope": "once",
        }


@dataclass(frozen=True, slots=True)
class ApprovalEvent:
    kind: str  # "approval.requested" | "approval.resolved"
    session_id: str
    turn_id: int
    payload: dict[str, Any]


ApprovalPublisher = Callable[[ApprovalEvent], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class ResolveOutcome:
    ok: bool
    error: ErrorCode | None = None
    status: ApprovalStatus | None = None


class InteractiveApprovalGate:
    def __init__(
        self,
        publish: ApprovalPublisher,
        *,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        self._publish = publish
        self._ttl = ttl_seconds
        self._clock = clock
        self._pending: dict[str, PendingApproval] = {}
        self._resolved: OrderedDict[str, ApprovalStatus] = OrderedDict()

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def has_pending(self, session_id: str) -> bool:
        return any(p.session_id == session_id for p in self._pending.values())

    # ------------------------------------------------------------ ApprovalGate protocol
    async def approve(self, request: ApprovalRequest, context: AgentContext) -> bool:
        turn_id = context.metadata.get("turn_id")
        if not isinstance(turn_id, int) or not context.session_id:
            logger.warning("approval refused: missing trusted session/turn binding")
            return False
        digest = params_hash(request.arguments)
        if request.arguments_checksum is not None and request.arguments_checksum != digest:
            logger.warning("approval refused: argument checksum mismatch")
            return False
        prompt_key, target = summarize_call(request.tool_name, request.arguments)
        loop = asyncio.get_running_loop()
        pending = PendingApproval(
            approval_id=f"apr-{secrets.token_hex(12)}",
            session_id=context.session_id,
            turn_id=turn_id,
            call_id=request.call_id,
            tool_name=request.tool_name,
            params_hash=digest,
            prompt_key=prompt_key,
            target=target,
            expires_at_monotonic=self._clock() + self._ttl,
            expires_at_utc=(datetime.now(UTC) + timedelta(seconds=self._ttl))
            .isoformat()
            .replace("+00:00", "Z"),
            future=loop.create_future(),
        )
        self._pending[pending.approval_id] = pending
        status = ApprovalStatus.CANCELLED
        try:
            await self._publish(
                ApprovalEvent(
                    "approval.requested",
                    pending.session_id,
                    pending.turn_id,
                    pending.requested_payload(),
                )
            )
            try:
                status = await asyncio.wait_for(asyncio.shield(pending.future), self._ttl)
            except TimeoutError:
                status = ApprovalStatus.EXPIRED
        finally:
            self._finish(pending, status)
        await self._publish(
            ApprovalEvent(
                "approval.resolved",
                pending.session_id,
                pending.turn_id,
                {
                    "approval_id": pending.approval_id,
                    "call_id": pending.call_id,
                    "decision": "approve" if status is ApprovalStatus.APPROVED else "deny",
                    "status": status.value,
                },
            )
        )
        return status is ApprovalStatus.APPROVED

    # ------------------------------------------------------------ user decisions
    def resolve(
        self, *, approval_id: str, decision: str, params_hash_echo: str, session_id: str
    ) -> ResolveOutcome:
        pending = self._pending.get(approval_id)
        if pending is None or pending.future.done():
            return ResolveOutcome(
                False, ErrorCode.APPROVAL_NOT_PENDING, self._resolved.get(approval_id)
            )
        if pending.session_id != session_id or pending.params_hash != params_hash_echo:
            # Wrong session or a decision about different parameters: never consumed.
            return ResolveOutcome(False, ErrorCode.APPROVAL_BINDING_MISMATCH)
        if self._clock() >= pending.expires_at_monotonic:
            pending.future.set_result(ApprovalStatus.EXPIRED)
            return ResolveOutcome(False, ErrorCode.APPROVAL_EXPIRED, ApprovalStatus.EXPIRED)
        status = ApprovalStatus.APPROVED if decision == "approve" else ApprovalStatus.DENIED
        pending.future.set_result(status)
        return ResolveOutcome(True, None, status)

    def cancel_session(self, session_id: str) -> int:
        """Session stop/restart: every pending approval resolves to CANCELLED."""
        return self._cancel(lambda p: p.session_id == session_id)

    def cancel_turns_before(self, session_id: str, turn_id: int) -> int:
        """Barge-in advanced the turn: approvals of superseded turns are cancelled."""
        return self._cancel(lambda p: p.session_id == session_id and p.turn_id < turn_id)

    def cancel_call(self, session_id: str, call_id: str) -> int:
        """Provider withdrew a call (interrupted turn / closed session): drop its approval."""
        return self._cancel(lambda p: p.session_id == session_id and p.call_id == call_id)

    def _cancel(self, predicate: Callable[[PendingApproval], bool]) -> int:
        cancelled = 0
        for pending in list(self._pending.values()):
            if predicate(pending) and not pending.future.done():
                pending.future.set_result(ApprovalStatus.CANCELLED)
                cancelled += 1
        return cancelled

    def _finish(self, pending: PendingApproval, status: ApprovalStatus) -> None:
        self._pending.pop(pending.approval_id, None)
        if not pending.future.done():
            pending.future.set_result(status)
        self._resolved[pending.approval_id] = status
        while len(self._resolved) > _RESOLVED_MEMORY:
            self._resolved.popitem(last=False)
