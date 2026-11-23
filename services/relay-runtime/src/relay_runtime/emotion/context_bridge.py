"""Emotion Context Bridge gate (09 §8, 03 §10.3) — evaluation only.

The bridge decides whether a *fixed, product-owned* tone hint could be attached
to the next provider turn. In WP-01 no provider declares a verified
context-insertion capability, so every evaluation returns ``applied=False``.
There is no send path in this module: an outbound transport may only be added
together with a live-verified provider capability (M-EM4).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Final

from relay_runtime.emotion.contract import EmotionMode, EmotionObservation

POLICY_VERSION: Final[str] = "emotion-context-v1"
MAX_AGE_S: Final[float] = 5.0
INSTRUCTION_HINT: Final[str] = (
    "Reply naturally; do not infer or name the user's mental state from this signal."
)


@dataclass(frozen=True, slots=True)
class ContextDecision:
    applied: bool
    reason_code: str
    context: dict[str, object] | None = None


class EmotionContextBridge:
    def __init__(self) -> None:
        self._applied_turns: set[tuple[str, int]] = set()

    def evaluate(
        self,
        observation: EmotionObservation | None,
        *,
        mode: EmotionMode,
        share_consent: bool,
        model_verified: bool,
        provider_supports_context: bool,
        current_session: str | None,
        current_turn: int | None,
        observed_at_monotonic: float,
        now_monotonic: float | None = None,
    ) -> ContextDecision:
        if mode is not EmotionMode.ADAPTIVE or not share_consent:
            return ContextDecision(False, "CONSENT_OR_MODE")
        if not model_verified:
            return ContextDecision(False, "MODEL_NOT_VERIFIED")
        if observation is None or observation.uncertain:
            return ContextDecision(False, "INSUFFICIENT_EVIDENCE")
        if (observation.session_id, observation.turn_id) != (current_session, current_turn):
            return ContextDecision(False, "STALE_TURN")
        now = time.monotonic() if now_monotonic is None else now_monotonic
        if now - observed_at_monotonic > MAX_AGE_S:
            return ContextDecision(False, "STALE_OBSERVATION")
        if not provider_supports_context:
            return ContextDecision(False, "PROVIDER_CONTEXT_UNSUPPORTED")
        key = (observation.session_id, observation.turn_id)
        if key in self._applied_turns:
            return ContextDecision(False, "ALREADY_APPLIED")
        self._applied_turns.add(key)
        return ContextDecision(
            True,
            "APPLIED",
            {
                "policy_version": POLICY_VERSION,
                "turn_id": observation.turn_id,
                "inference": {
                    "estimated_vocal_tone": observation.label,
                    "uncertain": False,
                    "instruction_hint": INSTRUCTION_HINT,
                },
            },
        )
