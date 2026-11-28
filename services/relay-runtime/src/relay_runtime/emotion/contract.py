"""Model-independent emotion contracts (09 §5, 03 §10).

Nothing here knows the friend's model: its format, labels, sample rate, window
and score semantics are UNKNOWN and must come from a validated manifest. The
manifest validator rejects placeholders and unsafe (pickle-based) formats.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EmotionMode(StrEnum):
    OFF = "off"
    VISUAL_ONLY = "visual_only"
    ADAPTIVE = "adaptive"


class ModelState(StrEnum):
    OFF = "off"  # mode off: engine not started
    UNAVAILABLE = "unavailable"  # no verified model/adapter
    LOADING = "loading"
    READY = "ready"
    DEGRADED = "degraded"
    ERROR = "error"


Quality = Literal["usable", "low_signal", "silence", "out_of_domain", "error"]
EmotionSource = Literal["local_emotion_model", "test_fake_adapter"]
ConfidenceKind = Literal["uncalibrated_model_score", "calibrated_probability"]
# Whether ``emotion`` is the model's estimate ("valid") or the neutral fallback, and why.
Validity = Literal["valid", "no_speech", "not_speech", "low_confidence", "error"]
# An estimate older than this says nothing about what is being said now.
VALID_FOR_MS: Final[int] = 8_000


@dataclass(frozen=True, slots=True)
class AudioWindow:
    session_id: str
    turn_id: int
    start_mono_ms: int
    end_mono_ms: int
    pcm_mono: bytes  # immutable copy; never a reference to a mutable capture buffer

    def __post_init__(self) -> None:
        if self.end_mono_ms <= self.start_mono_ms:
            raise ValueError("window end must be after start")


@dataclass(frozen=True, slots=True)
class RawInference:
    """What an adapter returns: a manifest label (or None) and an optional score."""

    label: str | None
    score: float | None
    quality: Quality


@dataclass(frozen=True, slots=True)
class EmotionObservation:
    session_id: str
    turn_id: int
    label: str | None  # None => uncertain/unknown; never a forced class
    score: float | None
    confidence_kind: ConfidenceKind
    quality: Quality
    model_id: str
    model_version: str
    source: EmotionSource
    start_mono_ms: int
    end_mono_ms: int
    latency_ms: float
    energy: float | None = None  # loudness of the window, 0..1; acoustic, not an emotion
    observed_at_ms: int = 0  # Unix time in milliseconds
    model_status: str = "ready"

    def __post_init__(self) -> None:
        if self.score is not None and (not math.isfinite(self.score) or not 0 <= self.score <= 1):
            raise ValueError("score must be finite and within 0..1")
        if self.end_mono_ms <= self.start_mono_ms:
            raise ValueError("capture window must have start < end")

    @property
    def uncertain(self) -> bool:
        return self.label is None or self.quality != "usable"

    @property
    def validity(self) -> Validity:
        if self.quality == "silence":
            return "no_speech"
        if self.quality == "out_of_domain":
            return "not_speech"
        if self.quality == "error":
            return "error"
        return "valid" if not self.uncertain else "low_confidence"

    @property
    def emotion(self) -> str:
        """The estimated class, or "neutral" whenever the estimate cannot be relied on."""
        return self.label if self.validity == "valid" and self.label else "neutral"

    def public(self) -> dict[str, object]:
        return {
            "session_id": self.session_id,
            "emotion": self.emotion,
            "validity": self.validity,
            "valid_for_ms": VALID_FOR_MS,
            "timestamp_ms": self.observed_at_ms,
            "energy": None if self.energy is None else round(self.energy, 3),
            "model_status": self.model_status,
            # The model's own score. Uncalibrated unless confidence_kind says otherwise, so
            # it is never shown as a percentage.
            "model_score": None if self.score is None else round(self.score, 4),
            "source": self.source,
            "model_id": self.model_id,
            "model_version": self.model_version,
            "label": self.label,
            "uncertain": self.uncertain,
            # Uncalibrated scores are not shown as probabilities (05 §8.2).
            "confidence": self.score if self.confidence_kind == "calibrated_probability" else None,
            "confidence_kind": self.confidence_kind,
            "quality": self.quality,
            "latency_ms": round(self.latency_ms, 3),
            "capture_window": {
                "start_monotonic_ms": self.start_mono_ms,
                "end_monotonic_ms": self.end_mono_ms,
            },
        }


# --------------------------------------------------------------------------- manifest
PLACEHOLDERS: Final[frozenset[str]] = frozenset(
    {
        "",
        "tbd",
        "todo",
        "to_be_filled",
        "to_be_computed",
        "to_be_verified",
        "placeholder",
        "unknown",
    }
)
SAFE_FORMATS: Final[frozenset[str]] = frozenset({"onnx", "safetensors"})
UNSAFE_SUFFIXES: Final[frozenset[str]] = frozenset(
    {".pt", ".pth", ".pkl", ".pickle", ".ckpt", ".bin"}
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _not_placeholder(value: str) -> str:
    if value.strip().lower() in PLACEHOLDERS:
        raise ValueError("placeholder values are not accepted")
    return value


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ManifestArtifact(_M):
    path: Annotated[str, Field(min_length=1, max_length=200)]
    sha256: str
    format: str
    size_bytes: Annotated[int, Field(gt=0)]

    @field_validator("sha256")
    @classmethod
    def _sha(cls, value: str) -> str:
        if not _SHA256.match(value):
            raise ValueError("sha256 must be 64 lowercase hex characters")
        return value

    @field_validator("format")
    @classmethod
    def _format(cls, value: str) -> str:
        if value not in SAFE_FORMATS:
            raise ValueError("model format is not on the safe-loader allowlist")
        return value

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        candidate = Path(value)
        if candidate.is_absolute() or ".." in candidate.parts or "\\" in value or ":" in value:
            raise ValueError("artifact path must be a relative file inside the model directory")
        if candidate.suffix.lower() in UNSAFE_SUFFIXES:
            raise ValueError("pickle-capable checkpoint formats are refused")
        return value


class ManifestRights(_M):
    owner: Annotated[str, Field(min_length=1)]
    license: Annotated[str, Field(min_length=1)]
    redistribution_approved: bool
    evidence_ref: str | None

    @field_validator("owner", "license")
    @classmethod
    def _filled(cls, value: str) -> str:
        return _not_placeholder(value)


class ManifestInput(_M):
    modality: Literal["audio", "text", "multimodal"]
    sample_rate_hz: Annotated[int, Field(ge=8000, le=192000)] | None
    channels: Annotated[int, Field(ge=1, le=2)] | None
    window_ms: Annotated[int, Field(ge=50, le=30000)] | None
    hop_ms: Annotated[int, Field(ge=10, le=30000)] | None

    @model_validator(mode="after")
    def _audio_requires_framing(self) -> ManifestInput:
        if self.modality in {"audio", "multimodal"} and None in (
            self.sample_rate_hz,
            self.channels,
            self.window_ms,
            self.hop_ms,
        ):
            raise ValueError("audio models must declare sample rate, channels, window and hop")
        return self


class ManifestOutput(_M):
    labels: Annotated[list[str], Field(min_length=2, max_length=32)]
    score_semantics: Literal["softmax", "sigmoid", "logit", "calibrated_probability"]
    calibration_version: str | None
    uncertain_threshold: Annotated[float, Field(ge=0.0, le=1.0)]

    @field_validator("labels")
    @classmethod
    def _labels(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("labels must be unique")
        for label in value:
            if not re.match(r"^[a-z][a-z0-9_]{0,31}$", label):
                raise ValueError("labels must be short snake_case identifiers")
        return value


class ModelManifest(_M):
    schema_version: Literal["1"]
    model_id: Annotated[str, Field(min_length=1, max_length=64)]
    version: Annotated[str, Field(min_length=1, max_length=32)]
    artifact: ManifestArtifact
    rights: ManifestRights
    input: ManifestInput
    preprocessing_version: str
    output: ManifestOutput
    runtime: Literal["onnxruntime-cpu", "test-fake"]

    @field_validator("model_id", "version", "preprocessing_version")
    @classmethod
    def _filled(cls, value: str) -> str:
        return _not_placeholder(value)

    @property
    def release_ready(self) -> bool:
        """Release gate (PRD-EM-001): written redistribution approval + evidence."""
        return self.rights.redistribution_approved and bool(self.rights.evidence_ref)


class ArtifactIntegrityError(Exception):
    pass


def verify_artifact(manifest: ModelManifest, model_dir: Path) -> Path:
    """Hash-check the artifact inside ``model_dir`` without loading/executing it."""
    root = model_dir.resolve()
    target = (root / manifest.artifact.path).resolve()
    if root not in target.parents:
        raise ArtifactIntegrityError("artifact escapes the model directory")
    if not target.is_file() or target.is_symlink():
        raise ArtifactIntegrityError("artifact missing or not a regular file")
    if target.stat().st_size != manifest.artifact.size_bytes:
        raise ArtifactIntegrityError("artifact size mismatch")
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    if digest.hexdigest() != manifest.artifact.sha256:
        raise ArtifactIntegrityError("artifact sha256 mismatch")
    return target
