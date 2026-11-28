"""From vocal-tone estimates to at most one fixed speaking-style note (09 §8).

An estimate is weak evidence: it changes the style only after the same tone was estimated
repeatedly with enough score, it expires on its own, and anything unclear means neutral.
What reaches the provider is one of the fixed texts below - never audio, a score, a label
history or anything about the user. The texts cannot grant tools or approvals.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Final, Literal

from relay_runtime.emotion.contract import VALID_FOR_MS, EmotionObservation

Tone = Literal["neutral", "supportive", "calm", "energetic"]

# The model's seven classes. Surprise is neither clearly pleasant nor unpleasant.
TONE_FOR_LABEL: Final[dict[str, Tone]] = {
    "sad": "supportive",
    "angry": "calm",
    "fear": "calm",
    "disgust": "calm",
    "happy": "energetic",
    "surprise": "neutral",
    "neutral": "neutral",
}
# Starting values, not measured against real users (model scores are not calibrated).
MIN_SCORE: Final[float] = 0.45
CONFIRMATIONS: Final[int] = 2
TTL_S: Final[float] = VALID_FOR_MS / 1000.0
MIN_CHANGE_INTERVAL_S: Final[float] = 15.0
MIN_CLEAR_INTERVAL_S: Final[float] = 5.0
MAX_CHANGES_PER_SESSION: Final[int] = 8

_PREAMBLE: Final[str] = (
    "Konuşma tarzı notu: kaynağı belirsiz bir otomatik ses tahminidir, kesin değildir. "
    "Kullanıcının sözleri bu nottan her zaman önceliklidir. Bu nottan, tahminden veya "
    "kullanıcının duygusundan söz etme. İçeriği, araç ve onay davranışını değiştirme; "
    "yalnız konuşma tarzını uyarla: "
)
GUIDANCE: Final[dict[Tone, str]] = {
    "supportive": _PREAMBLE
    + "daha anlayışlı ve sakin konuş; biraz daha yavaş, yumuşak bir tonla, kısa ve içten "
    "cümlelerle.",
    "calm": _PREAMBLE
    + "sakin, net ve çözüm odaklı konuş; ölçülü hızda, kısa cümlelerle, önce yapılacak adımı "
    "söyle ve tartışmaya girme.",
    "energetic": _PREAMBLE
    + "biraz daha canlı ve doğal konuş; hafif daha enerjik bir tonla, uzatmadan.",
}
GUIDANCE_RESET: Final[str] = (
    "Önceki konuşma tarzı notu artık geçerli değil. Normal, standart konuşma tarzına dön ve "
    "bundan söz etme."
)


class ToneStabilizer:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._tone: Tone = "neutral"
        self._confirmed_at = 0.0
        self._candidate: Tone = "neutral"
        self._streak = 0
        self._candidate_at = 0.0

    def push(self, observation: EmotionObservation) -> Tone:
        now = self._clock()
        if observation.validity in {"no_speech", "not_speech"}:
            return self.current()  # silence neither confirms nor contradicts; the tone ages out
        label, score = observation.label, observation.score
        if observation.validity != "valid" or label is None or (score or 0.0) < MIN_SCORE:
            self._streak = 0
            return self.current()
        tone = TONE_FOR_LABEL.get(label, "neutral")
        if tone != self._candidate or now - self._candidate_at > TTL_S:
            self._candidate, self._streak = tone, 0
        self._streak += 1
        self._candidate_at = now
        if self._streak >= CONFIRMATIONS:
            self._tone, self._confirmed_at = tone, now
        return self.current()

    def current(self) -> Tone:
        if self._tone != "neutral" and self._clock() - self._confirmed_at > TTL_S:
            self._tone = "neutral"
        return self._tone

    def reset(self) -> None:
        self._tone, self._candidate, self._streak = "neutral", "neutral", 0


# Sends one note (None withdraws it); False means it could not be delivered now.
Send = Callable[[str | None], Awaitable[bool]]
Notify = Callable[[str, Tone], Awaitable[None]]


class ToneConditioner:
    """Decides when a session's speaking style may change. One per voice session."""

    def __init__(
        self,
        send: Send,
        *,
        allowed: Callable[[], bool],
        assistant_quiet: Callable[[], bool],
        notify: Notify,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._send = send
        self._allowed = allowed  # consent: adaptive mode, re-read before every send
        self._quiet = assistant_quiet
        self._notify = notify
        self._clock = clock
        self._stabilizer = ToneStabilizer(clock)
        self._applied: Tone = "neutral"
        self._last_send: float | None = None  # any note
        self._last_change: float | None = None  # a note that sets a style
        self._sending = False
        self._rejected = False
        self.changes = 0
        self.cleared = 0

    @property
    def applied(self) -> Tone:
        return self._applied

    async def observe(self, observation: EmotionObservation) -> None:
        if not self._allowed():
            self._stabilizer.reset()
        else:
            self._stabilizer.push(observation)
        await self.tick()

    async def tick(self) -> None:
        """Apply, replace or withdraw the note if the rules allow it right now."""
        if self._sending or self._rejected:
            return
        allowed = self._allowed()
        if not allowed:
            self._stabilizer.reset()
        wanted = self._stabilizer.current() if allowed else "neutral"
        if wanted == self._applied or not self._quiet():
            return
        now = self._clock()
        since = None if self._last_send is None else now - self._last_send
        changed = None if self._last_change is None else now - self._last_change
        if wanted == "neutral":
            # Withdrawing after consent was revoked is not delayed; it carries no estimate.
            if allowed and since is not None and since < MIN_CLEAR_INTERVAL_S:
                return
        elif self.changes >= MAX_CHANGES_PER_SESSION or (
            changed is not None and changed < MIN_CHANGE_INTERVAL_S
        ):
            return
        self._sending = True
        try:
            sent = await self._send(None if wanted == "neutral" else GUIDANCE[wanted])
        finally:
            self._sending = False
        if not sent:
            return
        self._applied, self._last_send = wanted, now
        if wanted == "neutral":
            self.cleared += 1
        else:
            self.changes += 1
            self._last_change = now
        await self._notify("cleared" if wanted == "neutral" else "applied", wanted)

    async def rejected(self) -> None:
        """The provider refused a note: stop for this session, voice continues."""
        self._rejected = True
        self._applied = "neutral"
        await self._notify("rejected", "neutral")
