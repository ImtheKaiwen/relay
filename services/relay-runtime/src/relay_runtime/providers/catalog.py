"""Provider/model catalog with honest availability (PRD-004, 05 S3).

Selection rules (fail closed):

* unknown provider/model -> ``MODEL_UNSUPPORTED``;
* live providers are ``not_verified`` and only selectable when a developer sets
  ``RELAY_ENABLE_UNVERIFIED_LIVE=1`` *and* a key was handed over by the host;
* no prices are embedded: a source-dated pricing catalog does not exist yet.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from relay_runtime.contracts.envelope import ErrorCode
from relay_runtime.providers.base import ProviderDescriptor, RealtimeProvider
from relay_runtime.providers.fake import FAKE_DESCRIPTOR, FakeScriptedProvider
from relay_runtime.providers.openai_gateway import (
    OPENAI_GPT_LIVE_DESCRIPTOR,
    OPENAI_REALTIME_DESCRIPTOR,
    build_gateway_provider,
)


@dataclass(frozen=True, slots=True)
class Selection:
    provider: RealtimeProvider | None
    error: ErrorCode | None


class ProviderCatalog:
    def __init__(
        self,
        *,
        allow_unverified_live: bool,
        get_api_key: Callable[[], str | None],
        allow_fake: bool = True,
    ) -> None:
        self._allow_live = allow_unverified_live
        self._get_api_key = get_api_key
        self._allow_fake = allow_fake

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
            entries.append(entry)
        return {"providers": entries, "pricing_catalog": None, "api_key_configured": has_key}

    def _selectable(self, descriptor: ProviderDescriptor, has_key: bool) -> tuple[bool, str | None]:
        if descriptor.verification == "test_only":
            return (self._allow_fake, None if self._allow_fake else "FAKE_DISABLED")
        if not self._allow_live:
            return (False, "LIVE_NOT_VERIFIED")
        if descriptor.requires_api_key and not has_key:
            return (False, "KEY_MISSING")
        return (True, None)

    def select(self, provider_id: str, model_id: str, *, session_id: str) -> Selection:
        descriptor = next((d for d in self.descriptors() if d.provider_id == provider_id), None)
        if descriptor is None or model_id not in descriptor.models:
            return Selection(None, ErrorCode.MODEL_UNSUPPORTED)
        api_key = self._get_api_key()
        selectable, reason = self._selectable(descriptor, api_key is not None)
        if not selectable:
            code = ErrorCode.KEY_MISSING if reason == "KEY_MISSING" else ErrorCode.MODEL_UNSUPPORTED
            return Selection(None, code)
        if descriptor.verification == "test_only":
            return Selection(FakeScriptedProvider(), None)
        assert api_key is not None
        try:
            provider = build_gateway_provider(
                provider_id, session_id=session_id, api_key=api_key, model=model_id
            )
        except ImportError:
            return Selection(None, ErrorCode.PROVIDER_UNAVAILABLE)
        return Selection(provider, None)
