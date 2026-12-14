"""Bounded Stage 5 observation contracts and independent evidence channels."""
from dataclasses import dataclass
from enum import Enum
from math import isfinite


class Channel(str, Enum):
    ROUTINE = "routine"
    TARGETED = "targeted"
    AUDIT = "audit"


def number(value, low, high):
    return type(value) in (int, float) and isfinite(value) and low <= value <= high


def clip(value, low=0., high=1.):
    return min(high, max(low, value))


@dataclass(frozen=True, slots=True)
class Settings:
    minimum_support: float = 3.
    long_seconds: float = 30.
    short_seconds: float = 5.
    half_life_min: float = 5.
    half_life_max: float = 25.
    confidence_spacing: float = .5
    confidence_gain: float = .10
    max_observation_age: float = 5.
    individual_alpha_gain: float = .25
    individual_beta_gain: float = .5
    behavior_weights: tuple = (.45, .35, .20)
    recurrence_threshold: float = .25
    k_min: int = 3
    k_max: int = 10
    coverage_min: float = .60
    region_dwell: float = 2.
    region_interval: float = 5.
    region_half_life: float = 120.
    exposure_floor_hours: float = .005
    incident_delay: float = 2.
    identity_ttl: float = 120.
    beta_correction_limit: float = .01

    def __post_init__(self):
        limits = {
            "minimum_support": (2, 100), "long_seconds": (1, 3600), "short_seconds": (.5, 600),
            "half_life_min": (.5, 600), "half_life_max": (.5, 3600), "confidence_spacing": (.1, 60),
            "max_observation_age": (.5, 120),
            "confidence_gain": (0, 1), "individual_alpha_gain": (0, 1), "recurrence_threshold": (0, 1),
            "individual_beta_gain": (0, 1),
            "coverage_min": (0, 1), "region_dwell": (0, 60), "region_interval": (.5, 120),
            "region_half_life": (1, 3600), "exposure_floor_hours": (0.000001, 1),
            "incident_delay": (.1, 120), "identity_ttl": (1, 3600), "beta_correction_limit": (0, .05),
        }
        for name, bounds in limits.items():
            if not number(getattr(self, name), *bounds):
                raise ValueError(f"Invalid Stage 5 setting {name}")
        if not 1 <= self.k_min <= self.k_max <= 1000 or any(type(x) is not int for x in (self.k_min, self.k_max)):
            raise ValueError("Expected integer K bounds in 1–1000")
        if self.long_seconds <= self.short_seconds or self.half_life_max < self.half_life_min:
            raise ValueError("Evidence timescales must be ordered")
        if (type(self.behavior_weights) is not tuple or len(self.behavior_weights) != 3
                or not all(number(x, 0, 1) for x in self.behavior_weights)
                or abs(sum(self.behavior_weights)-1) > 1e-9):
            raise ValueError("Behavior weights must be nonnegative and sum to one")


@dataclass(frozen=True, slots=True)
class Observation:
    stamp: float
    received: float
    consistent: bool
    severity: float
    quality: float | None
    channel: Channel
    provenance: str

    def __post_init__(self):
        if (not number(self.stamp, 0, 1e9) or not number(self.received, 0, 1e9)
                or self.stamp > self.received + .000051 or type(self.consistent) is not bool
                or not number(self.severity, 0, 1) or (self.quality is not None and not number(self.quality, 0, 1))
                or not isinstance(self.channel, Channel) or not self.provenance or len(self.provenance) > 40):
            raise ValueError("Invalid Stage 5 observation")


@dataclass(frozen=True, slots=True)
class Statistics:
    support: float
    coverage: float | None
    valid: float | None
    violation_severity: float | None
    recurrence: float | None
    stability: float | None
    mean_severity: float | None


@dataclass(slots=True)
class Moments:
    """IIR moments decay by elapsed simulation seconds."""
    eligible: float = 0.
    observed: float = 0.
    valid: float = 0.
    severity: float = 0.
    pairs: float = 0.
    recurrence: float = 0.

    def decay(self, factor):
        self.eligible *= factor
        self.observed *= factor
        self.valid *= factor
        self.severity *= factor
        self.pairs *= factor
        self.recurrence *= factor

    def add(self, observation, compatible):
        self.observed += 1
        if observation.quality is None or observation.quality <= 0:
            return
        self.eligible += 1
        self.valid += int(observation.consistent)
        self.severity += 0. if observation.consistent else observation.severity
        if compatible is not None:
            self.pairs += 1
            self.recurrence += int(not compatible and not observation.consistent)

    def summarize(self, factor, settings):
        n = self.eligible*factor
        coverage = self.eligible/self.observed if self.observed*factor >= 1. else None
        if n < settings.minimum_support:
            return Statistics(n, coverage, None, None, None, None, None)
        valid = self.valid/self.eligible
        hvs = self.severity/(self.eligible-self.valid) if self.eligible-self.valid > 1e-9 else 0.
        recurrence = self.recurrence/self.pairs if self.pairs*factor >= settings.minimum_support-1 else None
        stability = valid*(1-recurrence) if recurrence is not None else None
        return Statistics(n, coverage, valid, hvs, recurrence, stability, self.severity/self.eligible)


class Evidence:
    __slots__ = ("stamp", "time", "previous", "long", "short", "last_credit", "effective",
                 "confidence", "aged_at", "half_life", "provenance", "count")

    def __init__(self, settings, *, now=0., confidence=0., effective=0.):
        self.stamp = -1.
        self.time = now
        self.previous = None
        self.long = Moments()
        self.short = Moments()
        self.last_credit = -1e9
        self.effective = effective
        self.confidence = confidence
        self.aged_at = now
        self.half_life = settings.half_life_min
        self.provenance = None
        self.count = 0

    def statistics(self, now, settings):
        age = max(0., now-self.time)
        return (self.long.summarize(2**(-age/settings.long_seconds), settings),
                self.short.summarize(2**(-age/settings.short_seconds), settings))

    def observe(self, observation, settings):
        if observation.stamp <= self.stamp or observation.received < self.time:
            return False
        elapsed = observation.received-self.time
        self.long.decay(2**(-elapsed/settings.long_seconds))
        self.short.decay(2**(-elapsed/settings.short_seconds))
        previous = self.previous if elapsed <= settings.short_seconds else None
        self.long.add(observation, previous)
        self.short.add(observation, previous)
        self.previous = observation.consistent if observation.quality else None
        self.time, self.stamp, self.provenance = observation.received, observation.stamp, observation.provenance
        self.count += 1
        return True

    def aged(self, now):
        factor = 2**(-max(0., now-self.aged_at)/self.half_life)
        return self.confidence*factor, self.effective*factor

    def update_confidence(self, observation, settings, k, short):
        now = observation.received
        confidence, effective = self.aged(now)
        weight = 0.
        if observation.quality and now-self.last_credit >= settings.confidence_spacing-1e-9:
            weight = observation.quality
            self.last_credit = now
        self.effective = effective+weight
        cap = self.effective/(self.effective+k)
        self.confidence = min(cap, confidence+settings.confidence_gain*weight)
        self.aged_at = now
        self.half_life = settings.half_life_min
        if short.stability is not None:
            self.half_life += (settings.half_life_max-settings.half_life_min)*short.stability


def behavior(stats, settings, *, method="protected"):
    if method == "severity_only":
        return None if stats.mean_severity is None else 2*stats.mean_severity-1
    if stats.valid is None or stats.coverage is None or stats.coverage < settings.coverage_min:
        return None
    if method == "valid_invalid":
        return 1-2*stats.valid
    if stats.recurrence is None:
        return None
    values = (1-stats.valid, stats.violation_severity, stats.recurrence)
    base = 2*sum(w*v for w, v in zip(settings.behavior_weights, values))-1
    return max(base, 0.) if method == "protected" and stats.recurrence >= settings.recurrence_threshold else base
