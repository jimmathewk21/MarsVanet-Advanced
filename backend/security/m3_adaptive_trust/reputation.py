"""Adaptive trust state for one simulated vehicle identity."""
from dataclasses import dataclass
from math import inf

DEFAULT_RECOVERY_SECONDS = 2.0
DEFAULT_RECOVERY_RATE = .025
CONFIDENCE_INCREMENT = .10
CONFIDENCE_SPACING = .5
CONFIDENCE_THRESHOLD = .60


@dataclass
class AdaptiveTrust:
    score: float
    initial_prior: float
    confidence: float = 0
    latest_timestamp: float = -inf
    previous_report: object = None
    streak: int = 0
    streak_started: float | None = None
    last_confidence_at: float = -inf
    invalid_streak: int = 0
    confirmed: bool = False
    latest: dict | None = None

    def clear_streak(self):
        self.streak = 0
        self.streak_started = None

    @property
    def classification(self):
        if self.confirmed:
            return "CONFIRMED_INCONSISTENT"
        if self.invalid_streak:
            return "SUSPICIOUS"
        if self.confidence < CONFIDENCE_THRESHOLD:
            return "PROVISIONAL"
        return "OBSERVED"

    def observe(self, result, timestamp, now, profile, fallback, min_seconds, rate, confidence_gain):
        """Caller rejects repeated/out-of-order timestamps before checking motion."""
        self.latest_timestamp = timestamp
        before, confidence_before = self.score, self.confidence
        if not result.consistent:
            self.clear_streak()
            self.invalid_streak += 1
            self.confirmed |= self.invalid_streak >= 2
            self.score = max(0.0, before - profile.alpha * result.severity)
            explanation = "Invalid physical observation; recovery streak reset"
        else:
            self.invalid_streak = 0
            if now - self.last_confidence_at >= CONFIDENCE_SPACING - 1e-9:
                self.confidence = min(1.0, round(self.confidence + confidence_gain, 10))
                self.last_confidence_at = now
            self.streak += 1
            if self.streak_started is None:
                self.streak_started = now
            elapsed = now - self.streak_started
            reward = min(profile.beta, 1.0 - before)
            if (self.streak >= profile.k and elapsed + 1e-9 >= min_seconds
                    and elapsed * rate + 1e-9 >= reward):
                self.score = min(1.0, before + profile.beta)
                self.clear_streak()
                if self.score >= .60:
                    self.confirmed = False
                explanation = "Distinct valid streak met elapsed-time and recovery-cap gates"
            else:
                explanation = "Valid observation; waiting for recovery gates"
        self.latest = dict(profile.evidence(), fallback_reason=fallback, time=now,
                           message_timestamp=timestamp, consistent=result.consistent,
                           reason=result.reason, severity=result.severity, before=before,
                           after=self.score, delta=self.score-before, confidence=self.confidence,
                           confidence_before=confidence_before, classification=self.classification,
                           explanation=explanation, streak=self.streak,
                           min_recovery_seconds=min_seconds, recovery_rate=rate,
                           confidence_gain=confidence_gain)
        return self.latest
