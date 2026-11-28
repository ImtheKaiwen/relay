"""When may an estimate change the speaking style? (WP-05D.5). Fake clock, no model."""

from __future__ import annotations

from typing import Any

import pytest

from relay_runtime.emotion.contract import VALID_FOR_MS, EmotionObservation, Quality
from relay_runtime.emotion.engine import loudness
from relay_runtime.emotion.tone import (
    GUIDANCE,
    MAX_CHANGES_PER_SESSION,
    ToneConditioner,
    ToneStabilizer,
)


def obs(
    label: str | None = "sad", score: float | None = 0.8, quality: Quality = "usable"
) -> EmotionObservation:
    return EmotionObservation(
        session_id="ses-1",
        turn_id=1,
        label=label,
        score=score,
        confidence_kind="uncalibrated_model_score",
        quality=quality,
        model_id="m",
        model_version="1",
        source="test_fake_adapter",
        start_mono_ms=0,
        end_mono_ms=3000,
        latency_ms=1.0,
    )


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.mark.parametrize(
    ("observation", "validity", "emotion"),
    [
        (obs(), "valid", "sad"),
        (obs(None, 0.2), "low_confidence", "neutral"),
        (obs(None, None, "silence"), "no_speech", "neutral"),
        (obs(None, None, "out_of_domain"), "not_speech", "neutral"),
        (obs(None, None, "low_signal"), "low_confidence", "neutral"),
        (obs(None, None, "error"), "error", "neutral"),
    ],
)
def test_anything_unclear_is_reported_as_neutral_and_says_why(
    observation: EmotionObservation, validity: str, emotion: str
) -> None:
    public = observation.public()
    assert (public["validity"], public["emotion"]) == (validity, emotion)
    assert public["valid_for_ms"] == VALID_FOR_MS and public["session_id"] == "ses-1"
    assert public["confidence"] is None, "an uncalibrated score is never a confidence"


def test_loudness_is_a_bounded_acoustic_measure() -> None:
    assert loudness(b"") == 0.0 and loudness(bytes(3200)) == 0.0
    quiet = loudness((100).to_bytes(2, "little") * 1600)
    loud = loudness((20000).to_bytes(2, "little") * 1600)
    assert 0.0 < quiet < loud <= 1.0


def test_one_estimate_is_not_enough_and_two_agreeing_are() -> None:
    stable = ToneStabilizer(Clock())
    assert stable.push(obs()) == "neutral"
    assert stable.push(obs()) == "supportive"


@pytest.mark.parametrize(
    "labels",
    [
        ["sad", "happy", "sad", "happy", "angry", "sad"],  # conflicting, rapid changes
        ["sad", None, "sad", None, "sad", None],  # low confidence breaks the streak
        ["neutral"] * 6,
        ["surprise"] * 6,
    ],
)
def test_unsettled_estimates_stay_neutral(labels: list[str | None]) -> None:
    stable = ToneStabilizer(Clock())
    assert {stable.push(obs(label)) for label in labels} == {"neutral"}


def test_a_weak_score_never_counts() -> None:
    stable = ToneStabilizer(Clock())
    assert {stable.push(obs("angry", 0.4)) for _ in range(5)} == {"neutral"}


def test_silence_neither_confirms_nor_keeps_a_tone_alive() -> None:
    clock = Clock()
    stable = ToneStabilizer(clock)
    stable.push(obs())
    tone = stable.push(obs())
    for _ in range(4):
        clock.now += 2.0
        tone = stable.push(obs(None, None, "silence"))
    assert tone == "supportive"
    clock.now += 0.5
    assert stable.current() == "neutral", "older than the validity period"
    assert stable.push(obs()) == "neutral", "an expired streak is not resumed"


class Session:
    """A conditioner with a scripted provider."""

    def __init__(self) -> None:
        self.clock = Clock()
        self.sent: list[str | None] = []
        self.states: list[tuple[str, str]] = []
        self.allowed = True
        self.quiet = True
        self.accept = True
        self.conditioner = ToneConditioner(
            self.send,
            allowed=lambda: self.allowed,
            assistant_quiet=lambda: self.quiet,
            notify=self.notify,
            clock=self.clock,
        )

    async def send(self, guidance: str | None) -> bool:
        if self.accept:
            self.sent.append(guidance)
        return self.accept

    async def notify(self, state: str, tone: Any) -> None:
        self.states.append((state, tone))

    async def hear(self, label: str, times: int = 2) -> None:
        for _ in range(times):
            self.clock.now += 1.0
            await self.conditioner.observe(obs(label))


async def test_a_settled_tone_is_sent_once_and_withdrawn_when_it_expires() -> None:
    s = Session()
    await s.hear("sad", 6)
    assert s.sent == [GUIDANCE["supportive"]], "repeating the same tone sends nothing more"
    s.clock.now += VALID_FOR_MS / 1000 + 1
    await s.conditioner.tick()
    assert s.sent[1:] == [None]
    assert s.states == [("applied", "supportive"), ("cleared", "neutral")]


async def test_the_style_does_not_jump_between_tones() -> None:
    s = Session()
    await s.hear("sad")
    await s.hear("happy", 4)
    assert len(s.sent) == 1, "another tone has to wait for the minimum interval"
    s.clock.now += 20
    await s.hear("happy")
    assert s.sent[-1] == GUIDANCE["energetic"]
    assert GUIDANCE["energetic"] not in s.sent[:-1]


async def test_notes_per_session_are_capped_but_the_last_can_still_be_withdrawn() -> None:
    s = Session()
    for index in range(MAX_CHANGES_PER_SESSION + 4):
        s.clock.now += 20
        await s.hear("sad" if index % 2 else "angry")
    assert s.conditioner.changes == MAX_CHANGES_PER_SESSION
    s.clock.now += 60
    await s.conditioner.tick()
    assert s.sent[-1] is None


async def test_nothing_is_sent_over_the_assistant_or_before_delivery_works() -> None:
    s = Session()
    s.quiet = False
    await s.hear("sad", 3)
    assert s.sent == []
    s.quiet, s.accept = True, False
    await s.hear("sad")
    assert s.sent == [] and s.conditioner.applied == "neutral" and s.states == []
    s.accept = True
    await s.hear("sad", 1)
    assert s.sent == [GUIDANCE["supportive"]]


async def test_without_consent_nothing_leaves_and_revoking_withdraws_at_once() -> None:
    s = Session()
    s.allowed = False
    await s.hear("sad", 5)
    assert s.sent == []
    s.allowed = True
    await s.hear("sad")
    s.allowed = False
    await s.conditioner.tick()
    assert s.sent == [GUIDANCE["supportive"], None]
    await s.hear("angry", 5)
    assert len(s.sent) == 2


async def test_a_rejected_note_ends_style_changes_for_the_session() -> None:
    s = Session()
    await s.hear("sad")
    await s.conditioner.rejected()
    s.clock.now += 60
    await s.hear("happy", 5)
    assert len(s.sent) == 1 and s.states[-1] == ("rejected", "neutral")


def test_every_note_is_fixed_text_that_grants_nothing() -> None:
    for note in GUIDANCE.values():
        assert "sözleri bu nottan her zaman önceliklidir" in note
        assert "duygusundan söz etme" in note and "onay davranışını değiştirme" in note
        assert len(note) <= 1000
