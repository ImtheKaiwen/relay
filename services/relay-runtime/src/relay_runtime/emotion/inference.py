"""Inference port shared by in-process adapters and a future separate worker.

Only ``UnavailableAdapter`` ships for production paths: no real model has been
delivered (M-EM0 BLOCKED). A real adapter must be added only after the model's
format, rights and golden fixtures are known (09 §14).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from relay_runtime.emotion.contract import AudioWindow, ModelManifest, RawInference


@runtime_checkable
class EmotionModelAdapter(Protocol):
    @property
    def manifest(self) -> ModelManifest | None: ...

    async def load(self) -> None:
        """Validate artifact + warm up. Raise to signal unavailability."""
        ...

    async def infer(self, window: AudioWindow) -> RawInference: ...

    async def close(self) -> None: ...


class EmotionModelUnavailableError(RuntimeError):
    pass


class UnavailableAdapter:
    """Default adapter: reports that no verified model exists (never fabricates)."""

    reason = "MODEL_NOT_PROVIDED"

    @property
    def manifest(self) -> ModelManifest | None:
        return None

    async def load(self) -> None:
        raise EmotionModelUnavailableError(self.reason)

    async def infer(self, window: AudioWindow) -> RawInference:
        raise EmotionModelUnavailableError(self.reason)

    async def close(self) -> None:
        return None
