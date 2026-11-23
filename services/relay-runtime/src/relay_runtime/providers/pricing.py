"""Source-dated OpenAI price records and live-test limits (WP-02, PRD-004).

Rules:

* Only prices read from OpenAI's official pricing/model pages are recorded, with
  the source URL and retrieval date. Nothing is extrapolated.
* ``estimate_usd_per_minute`` is filled only when the provider bills by duration
  (GPT-Live). For token-billed Realtime models OpenAI does not document an
  audio-tokens-per-minute ratio, so no per-minute estimate is shown.
* Estimates are **not** billing guarantees: the runtime can only stop a session
  after a wall-clock limit; actual charges come from the provider's usage data.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final, Literal

PRICING_SOURCE_URL: Final[str] = "https://developers.openai.com/api/docs/pricing"
PRICING_RETRIEVED_ON: Final[str] = "2026-11-23"

LIVE_NOTICE_VERSION: Final[str] = "live-cost-v1"
DEFAULT_LIVE_MAX_DURATION_S: Final[int] = 60
MIN_LIVE_MAX_DURATION_S: Final[int] = 15
HARD_LIVE_MAX_DURATION_S: Final[int] = 120
LIVE_WARN_THRESHOLD_USD: Final[float] = 0.20
MAX_LIVE_SESSIONS_PER_RUN: Final[int] = 3

PriceLabel = Literal[
    "audio_input_per_1m_tokens",
    "audio_cached_input_per_1m_tokens",
    "audio_output_per_1m_tokens",
    "text_input_per_1m_tokens",
    "text_output_per_1m_tokens",
    "active_session_per_minute",
]


@dataclass(frozen=True, slots=True)
class ModelPricing:
    model_id: str
    billing: Literal["per_token", "per_duration"]
    items: tuple[tuple[PriceLabel, float], ...]
    estimate_usd_per_minute: float | None
    notes: tuple[str, ...] = ()

    def public(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "currency": "USD",
            "billing": self.billing,
            "items": [{"label": label, "usd": usd} for label, usd in self.items],
            "estimate_usd_per_minute": self.estimate_usd_per_minute,
            "source_url": PRICING_SOURCE_URL,
            "retrieved_on": PRICING_RETRIEVED_ON,
            "notes": list(self.notes),
        }


GPT_REALTIME_PRICING: Final[ModelPricing] = ModelPricing(
    model_id="gpt-realtime",
    billing="per_token",
    items=(
        ("audio_input_per_1m_tokens", 32.00),
        ("audio_cached_input_per_1m_tokens", 0.40),
        ("audio_output_per_1m_tokens", 64.00),
        ("text_input_per_1m_tokens", 4.00),
        ("text_output_per_1m_tokens", 16.00),
    ),
    estimate_usd_per_minute=None,
    notes=(
        "per_minute_estimate_unavailable",
        "model_marked_deprecated_by_provider",
    ),
)

GPT_LIVE_PRICING: Final[dict[str, ModelPricing]] = {
    model: ModelPricing(
        model_id=model,
        billing="per_duration",
        items=(("active_session_per_minute", 0.05),),
        estimate_usd_per_minute=0.05,
        notes=("billed_per_second",),
    )
    for model in ("gpt-live-1", "gpt-live-1.1")
}


def live_limits(remaining_sessions: int) -> dict[str, Any]:
    return {
        "notice_version": LIVE_NOTICE_VERSION,
        "default_max_duration_s": DEFAULT_LIVE_MAX_DURATION_S,
        "min_max_duration_s": MIN_LIVE_MAX_DURATION_S,
        "max_duration_s": HARD_LIVE_MAX_DURATION_S,
        "warn_threshold_usd": LIVE_WARN_THRESHOLD_USD,
        "max_live_sessions_per_run": MAX_LIVE_SESSIONS_PER_RUN,
        "remaining_live_sessions": max(0, remaining_sessions),
    }


def estimate_cost_usd(pricing: ModelPricing | None, duration_s: int) -> float | None:
    """Upper-bound style estimate for duration-billed sessions; None if not computable."""
    if pricing is None or pricing.estimate_usd_per_minute is None:
        return None
    return round(pricing.estimate_usd_per_minute * duration_s / 60.0, 4)
