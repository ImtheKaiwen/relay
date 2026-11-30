"""Provider/model catalog with honest availability and live-cost guards (PRD-004, WP-02).

Selection rules (fail closed):

* unknown provider/model -> ``MODEL_UNSUPPORTED``;
* live (paid) providers need: live mode not disabled by the host, an API key handed
  over by the host, a ``live_consent`` acknowledging the current cost notice with a
  bounded duration, and a remaining per-run live-session budget
  (``MAX_LIVE_SESSIONS_PER_RUN``) so failures never trigger uncontrolled paid retries;
* prices are only shown from source-dated records (``providers/pricing.py``).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from relay_runtime.contracts.envelope import ErrorCode, LiveConsent
from relay_runtime.providers.base import ProviderDescriptor, RealtimeProvider
from relay_runtime.providers.fake import FAKE_DESCRIPTOR, FakeScriptedProvider
from relay_runtime.providers.openai_gateway import (
    OPENAI_GPT_LIVE_DESCRIPTOR,
    OPENAI_REALTIME_DESCRIPTOR,
    build_gateway_provider,
)
from relay_runtime.providers.pricing import (
    HARD_LIVE_MAX_DURATION_S,
    LIVE_NOTICE_VERSION,
    MAX_LIVE_SESSIONS_PER_RUN,
    MIN_LIVE_MAX_DURATION_S,
    live_limits,
)


class LiveBudget(Protocol):
    """How many paid sessions may still be started. The server shares one across runtimes."""

    def limit(self) -> int: ...

    def remaining(self) -> int: ...

    def consume(self) -> None: ...


class PerRunBudget:
    """The desktop rule: a fixed number of paid sessions per application run."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._started = 0

    def limit(self) -> int:
        return self._limit

    def remaining(self) -> int:
        return max(0, self._limit - self._started)

    def consume(self) -> None:
        self._started += 1


@dataclass(frozen=True, slots=True)
class Selection:
    provider: RealtimeProvider | None
    error: ErrorCode | None
    max_duration_s: int | None = None


class ProviderCatalog:
    def __init__(
        self,
        *,
        allow_live: bool,
        get_api_key: Callable[[], str | None],
        allow_fake: bool = True,
        tool_schemas: Callable[[], Iterable[dict[str, Any]]] = lambda: (),
        max_live_sessions: int = MAX_LIVE_SESSIONS_PER_RUN,
        budget: LiveBudget | None = None,
    ) -> None:
        self._allow_live = allow_live
        self._get_api_key = get_api_key
        self._allow_fake = allow_fake
        self._tool_schemas = tool_schemas
        self._budget = budget or PerRunBudget(max_live_sessions)

    @property
    def remaining_live_sessions(self) -> int:
        return self._budget.remaining()

    def descriptors(self) -> tuple[ProviderDescriptor, ...]:
        return (FAKE_DESCRIPTOR, OPENAI_REALTIME_DESCRIPTOR, OPENAI_GPT_LIVE_DESCRIPTOR)

    def snapshot(self) -> dict[str, Any]:
        has_key = self._get_api_key() is not None
        entries = []
        for descriptor in self.descriptors():
            entry = descriptor.public()
            selectable, reason = self._selectable(descriptor, has_key)
            entry["selectable"] = selectable
            entry["unavailable_reason"] = reason
            entry["live_limits"] = (
                live_limits(self.remaining_live_sessions, self._budget.limit())
                if descriptor.live
                else None
            )
            entries.append(entry)
        return {"providers": entries, "pricing_catalog": None, "api_key_configured": has_key}

    def _selectable(self, descriptor: ProviderDescriptor, has_key: bool) -> tuple[bool, str | None]:
        if descriptor.verification == "test_only":
            return (self._allow_fake, None if self._allow_fake else "FAKE_DISABLED")
        if not self._allow_live:
            return (False, "LIVE_DISABLED")
        if descriptor.requires_api_key and not has_key:
            return (False, "KEY_MISSING")
        if descriptor.live and self.remaining_live_sessions == 0:
            return (False, "LIVE_BUDGET_EXHAUSTED")
        return (True, None)

    def select(
        self,
        provider_id: str,
        model_id: str,
        *,
        session_id: str,
        live_consent: LiveConsent | None = None,
    ) -> Selection:
        descriptor = next((d for d in self.descriptors() if d.provider_id == provider_id), None)
        if descriptor is None or model_id not in descriptor.models:
            return Selection(None, ErrorCode.MODEL_UNSUPPORTED)
        api_key = self._get_api_key()
        selectable, reason = self._selectable(descriptor, api_key is not None)
        if not selectable:
            code = {
                "KEY_MISSING": ErrorCode.KEY_MISSING,
                "LIVE_BUDGET_EXHAUSTED": ErrorCode.LIVE_LIMIT_REACHED,
            }.get(reason or "", ErrorCode.MODEL_UNSUPPORTED)
            return Selection(None, code)
        if descriptor.verification == "test_only":
            return Selection(FakeScriptedProvider(), None)
        if (
            live_consent is None
            or live_consent.notice_version != LIVE_NOTICE_VERSION
            or not MIN_LIVE_MAX_DURATION_S
            <= live_consent.max_duration_s
            <= HARD_LIVE_MAX_DURATION_S
        ):
            return Selection(None, ErrorCode.LIVE_CONSENT_REQUIRED)
        assert api_key is not None
        try:
            provider = build_gateway_provider(
                provider_id,
                session_id=session_id,
                api_key=api_key,
                model=model_id,
                tool_schemas=self._tool_schemas(),
            )
        except ImportError:
            return Selection(None, ErrorCode.PROVIDER_UNAVAILABLE)
        # Budget is consumed when a paid session is constructed, success or not.
        self._budget.consume()
        return Selection(provider, None, max_duration_s=live_consent.max_duration_s)
