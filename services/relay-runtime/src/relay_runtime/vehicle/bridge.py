"""Runtime side of the ``vehicle/1`` request/answer exchange with the UI.

One request = one ``vehicle.command`` event; one answer = one ``vehicle.result`` command.
Each request has its own random id and belongs to one session. It is answered at most once:
an answer for an unknown, finished or foreign request changes nothing. No answer within the
timeout means the outcome is UNKNOWN (the UI may or may not have applied it) and is reported
exactly so. While an approval is waiting for the user, changing commands are refused with
``busy``: the assistant must not act around a question the user has not answered.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections.abc import Callable
from typing import Any, Final

logger = logging.getLogger(__name__)

VEHICLE_PROTOCOL: Final[str] = "vehicle/1"
DEFAULT_TIMEOUT_S: Final[float] = 3.0
MAX_PENDING: Final[int] = 8

# (session_id, turn_id, payload) -> False when there is no UI to send to.
Publish = Callable[[str, int, dict[str, Any]], bool]

_ERROR_CODES: Final[dict[str, str]] = {
    "unsupported": "VEHICLE_UNSUPPORTED",
    "not_ready": "VEHICLE_NOT_READY",
    "invalid_command": "TOOL_INVALID_ARGUMENTS",
    "invalid_value": "TOOL_INVALID_ARGUMENTS",
}


def _refused(code: str, **detail: Any) -> dict[str, Any]:
    return {"ok": False, "error_code": code, **detail}


class VehicleBridge:
    def __init__(
        self,
        publish: Publish,
        *,
        approval_pending: Callable[[str], bool],
        timeout_s: float = DEFAULT_TIMEOUT_S,
        record_round_trip: Callable[[float], None] = lambda _ms: None,
    ) -> None:
        self._publish = publish
        self._approval_pending = approval_pending
        self._timeout = timeout_s
        self._record = record_round_trip
        self._pending: dict[str, tuple[str, asyncio.Future[dict[str, Any] | None]]] = {}

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    async def request(
        self, session_id: str, turn_id: int, commands: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Send ``commands`` (empty = just report) and return the model-facing tool result."""
        if commands and self._approval_pending(session_id):
            return _refused(
                "VEHICLE_BUSY",
                reason="approval_pending",
                note="Nothing changed. The user must first answer the approval on screen.",
            )
        if len(self._pending) >= MAX_PENDING:
            return _refused("VEHICLE_BUSY", reason="too_many_requests", note="Nothing changed.")
        request_id = f"veh-{secrets.token_hex(8)}"
        future: asyncio.Future[dict[str, Any] | None] = asyncio.get_running_loop().create_future()
        self._pending[request_id] = (session_id, future)
        started = time.perf_counter()
        try:
            sent = self._publish(
                session_id,
                turn_id,
                {
                    "protocol": VEHICLE_PROTOCOL,
                    "vehicle_request_id": request_id,
                    "commands": commands,
                },
            )
            if not sent:
                return _refused("VEHICLE_UNAVAILABLE", note="Nothing was sent to the vehicle.")
            try:
                answer = await asyncio.wait_for(asyncio.shield(future), self._timeout)
            except TimeoutError:
                return _refused(
                    "VEHICLE_TIMEOUT",
                    note="No answer from the vehicle view: it is unknown whether anything changed.",
                )
        finally:
            self._pending.pop(request_id, None)
        if answer is None:
            return _refused(
                "VEHICLE_UNAVAILABLE",
                note="The session ended before the answer: the outcome is unknown.",
            )
        self._record((time.perf_counter() - started) * 1000.0)
        return _result(commands, answer)

    def resolve(self, session_id: str, request_id: str, answer: dict[str, Any]) -> bool:
        """Deliver the UI's answer. False for late, repeated, unknown or foreign answers."""
        pending = self._pending.get(request_id)
        if pending is None or pending[0] != session_id or pending[1].done():
            logger.info("ignored a vehicle answer that nothing is waiting for")
            return False
        pending[1].set_result(answer)
        return True

    def cancel_session(self, session_id: str) -> int:
        cancelled = 0
        for owner, future in list(self._pending.values()):
            if owner == session_id and not future.done():
                future.set_result(None)
                cancelled += 1
        return cancelled


def _result(commands: list[dict[str, Any]], answer: dict[str, Any]) -> dict[str, Any]:
    """Pair every command with its answer and say plainly what is and is not finished."""
    state = answer["state"]
    if not commands:
        return {"ok": True, "state": state}
    answers = answer["results"]
    if len(answers) != len(commands):
        return _refused("VEHICLE_UNAVAILABLE", note="The vehicle view answered incompletely.")
    results = [{"command": c, **a} for c, a in zip(commands, answers, strict=True)]
    failed = [a for a in answers if not a["ok"]]
    moving = any(o["current"] != o["target"] for o in state.get("openings", {}).values())
    notes = []
    if moving:
        notes.append("Accepted; parts are still moving. Say they are opening/closing, not done.")
    if not state.get("visible", True):
        notes.append("The vehicle view is not on screen right now.")
    output: dict[str, Any] = {
        "ok": not failed,
        "accepted": len(answers) - len(failed),
        "refused": len(failed),
        "results": results,
        "state": state,
    }
    if failed:
        output["error_code"] = _ERROR_CODES.get(str(failed[0].get("error")), "TOOL_FAILED")
        notes.append("Tell the user which parts were refused and why; do not claim them done.")
    if notes:
        output["note"] = " ".join(notes)
    return output
