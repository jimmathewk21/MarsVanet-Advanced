"""Bounded context references and conservative runtime admission."""
from collections import Counter, deque
from dataclasses import dataclass, field, replace
from math import isfinite, sqrt
from statistics import fmean, median, pvariance

from .preprocessing import (
    FEATURES, TIME_EPSILON, VOLUME_FEATURES, motion_context, prepare_observation,
    robust_deviation, transform,
)

MAX_VEHICLES = 128


@dataclass(frozen=True)
class BaselineSettings:
    min_samples: int = 6
    min_vehicles: int = 3
    samples_per_vehicle: int = 2
    max_samples: int = 32
    max_contexts: int = 96
    max_age: float = 180.0
    bootstrap_pps: float = 35.0
    bootstrap_bytes_per_second: float = 32768.0
    clean_windows: int = 2

    def __post_init__(self):
        integer_bounds = (
            (self.min_samples, 2, 128), (self.min_vehicles, 2, MAX_VEHICLES),
            (self.samples_per_vehicle, 1, 16), (self.max_samples, 2, 128),
            (self.max_contexts, 1, 256), (self.clean_windows, 2, 10),
        )
        number_bounds = (
            (self.max_age, 1, 3600), (self.bootstrap_pps, 1, 1e6),
            (self.bootstrap_bytes_per_second, 1, 1e9),
        )
        if (any(type(v) is not int or not lo <= v <= hi for v, lo, hi in integer_bounds)
                or any(type(v) not in (int, float) or not lo <= v <= hi for v, lo, hi in number_bounds)
                or not self.min_vehicles <= self.min_samples <= self.max_samples
                or 3 * self.samples_per_vehicle > self.min_samples):
            raise ValueError("Invalid traffic baseline settings")


@dataclass(frozen=True)
class Statistics:
    count: int
    vehicles: int
    mean: float
    variance: float
    std: float
    median: float
    mad: float


@dataclass(frozen=True)
class Reference:
    key: tuple
    count: int
    vehicles: int
    context_coverage: int
    last_update: float
    features: tuple


def _has_coverage(rows, settings):
    return len(rows) >= settings.min_samples and len({row.vehicle for row in rows}) >= settings.min_vehicles


def _statistics(rows, index, feature, settings):
    available = [row for row in rows if row.raw[index] is not None]
    if not _has_coverage(available, settings):
        return None
    values = [feature.scale(row.raw[index]) for row in available]
    middle = median(values)
    variance = pvariance(values)
    return Statistics(len(values), len({row.vehicle for row in available}),
                      fmean(values), variance, sqrt(variance), middle,
                      median(abs(value-middle) for value in values))


def _reference(key, rows, settings):
    if not _has_coverage(rows, settings):
        return None
    stats = tuple(_statistics(rows, index, feature, settings) for index, feature in enumerate(FEATURES))
    if not all(stats[:len(VOLUME_FEATURES)]):
        return None
    return Reference(key, len(rows), len({row.vehicle for row in rows}),
                     len({row.context for row in rows}), rows[-1].time, stats)


@dataclass(frozen=True)
class FrozenBaseline:
    """Immutable in-memory fitting result. Evaluation has no update method."""
    version: str
    as_of: float
    max_age: float
    references: tuple

    def select(self, observation):
        if observation.start + TIME_EPSILON < self.as_of:
            return None, "overlaps_fit_period"
        matches = {row.key: row for row in self.references}
        stale = False
        for key in observation.context.keys(observation.seconds):
            if key in matches:
                row = matches[key]
                if observation.time - row.last_update <= self.max_age:
                    return row, "matched"
                stale = True
        return None, "stale_reference" if stale else "insufficient_reference"


@dataclass
class _Cell:
    rows: deque = field(default_factory=deque)
    donors: Counter = field(default_factory=Counter)
    anchor: tuple | None = None
    last_update: float | None = None

    def remove(self, removed):
        self.rows.remove(removed)
        self.donors[removed.vehicle] -= 1
        if not self.donors[removed.vehicle]:
            del self.donors[removed.vehicle]


class ReferenceBank:
    """Training storage. Runtime admission and transformation are separate."""
    def __init__(self, settings=BaselineSettings(), *, version="runtime-v1"):
        if not isinstance(version, str) or not 1 <= len(version) <= 100:
            raise ValueError("A bounded, nonempty reference version is required")
        self.settings = settings
        self.version = version
        self.cells = {}
        self._last_sample = {}
        self._last_update = 0.0

    def _expire(self, cell, now):
        while cell.rows and now - cell.rows[0].time > self.settings.max_age:
            cell.remove(cell.rows[0])

    def admit(self, observation):
        """Store an already screened sample. False indicates overlap, quota or capacity."""
        if observation.time + TIME_EPSILON < self._last_update:
            raise ValueError("Training samples must be chronological")
        previous = self._last_sample.get(observation.vehicle)
        if (not observation.eligible_quality or any(v is None for v in observation.raw[:2])
                or previous is not None and observation.start + TIME_EPSILON < previous):
            return False
        if previous is None and len(self._last_sample) >= MAX_VEHICLES:
            return False
        self._last_sample[observation.vehicle] = observation.time
        self._last_update = observation.time
        stored = False
        for key in reversed(tuple(observation.context.keys(observation.seconds))):
            cell = self.cells.get(key)
            if cell is None:
                if len(self.cells) >= self.settings.max_contexts:
                    continue
                cell = self.cells[key] = _Cell()
            self._expire(cell, observation.time)
            if cell.donors[observation.vehicle] >= self.settings.samples_per_vehicle:
                oldest = next(row for row in cell.rows if row.vehicle == observation.vehicle)
                cell.remove(oldest)
            if len(cell.rows) == self.settings.max_samples:
                cell.remove(cell.rows[0])
            cell.rows.append(observation)
            cell.donors[observation.vehicle] += 1
            cell.last_update = observation.time
            stored = True
            if cell.anchor is None and _has_coverage(cell.rows, self.settings):
                cell.anchor = tuple(_statistics(cell.rows, index, feature, self.settings)
                                    for index, feature in enumerate(VOLUME_FEATURES))
        return stored

    def passes_anchor(self, observation):
        # A global anchor also screens samples offered to new or sparse contexts.
        for key in observation.context.keys(observation.seconds):
            cell = self.cells.get(key)
            if not cell or cell.anchor is None:
                continue
            for index, feature in enumerate(VOLUME_FEATURES):
                if robust_deviation(feature, observation.raw[index], cell.anchor[index]) > 3:
                    return False
        return True

    def select(self, observation):
        stale = False
        for key in observation.context.keys(observation.seconds):
            cell = self.cells.get(key)
            if cell is None:
                continue
            rows = [row for row in cell.rows
                    if row.time <= observation.start + TIME_EPSILON
                    and observation.time - row.time <= self.settings.max_age]
            reference = _reference(key, rows, self.settings)
            if reference:
                return reference, "matched"
            stale |= (cell.last_update is not None
                      and observation.time - cell.last_update > self.settings.max_age)
        return None, "stale_reference" if stale else "insufficient_reference"

    def freeze(self, as_of):
        if not isfinite(as_of) or as_of + TIME_EPSILON < self._last_update:
            raise ValueError("Freeze time precedes the most recent fit")
        rows = []
        for key, cell in self.cells.items():
            fresh = [row for row in cell.rows if as_of - row.time <= self.settings.max_age]
            reference = _reference(key, fresh, self.settings)
            if reference:
                rows.append(reference)
        return FrozenBaseline(self.version, as_of, self.settings.max_age, tuple(rows))


def fit_offline(observations, *, training_end, version, settings=BaselineSettings()):
    """Fit only a caller-supplied chronological training partition, then freeze."""
    if not isfinite(training_end) or training_end < 0:
        raise ValueError("Invalid training cutoff")
    bank = ReferenceBank(settings, version=version)
    previous = -1
    for observation in observations:
        if not previous <= observation.time <= training_end:
            raise ValueError("Training observation is out of order or beyond cutoff")
        bank.admit(observation)
        previous = observation.time
    return bank.freeze(training_end)


@dataclass
class _Admission:
    motion: object = None
    motion_since: float = 0.0
    last_alarm: float = float("-inf")
    last_window: float | None = None
    clean: int = 0
    category: str | None = None


class TrafficPreprocessing:
    """Coordinate window-rate fitting and keep one transformed result per vehicle."""
    def __init__(self, collector, settings=BaselineSettings()):
        self.settings = settings
        self.references = ReferenceBank(settings)
        self.frozen = None
        self.seconds = collector.lengths.medium
        self._next_sample = self.seconds
        if len(collector.vehicles) > MAX_VEHICLES:
            raise ValueError("Traffic preprocessing supports at most 128 registered vehicles")
        self._states = {
            vehicle: _Admission(motion=motion_context(record.motion) if record.since is not None else None,
                                motion_since=collector.time)
            for vehicle, record in collector.vehicles.items()
        }
        self.latest = {}

    def freeze_reference(self, now):
        if self.frozen is not None:
            raise ValueError("Traffic reference is already frozen")
        self.frozen = replace(self.references.freeze(now), version="runtime-v1:frozen")
        return self.frozen

    def flag(self, now, vehicle):
        state = self._states.get(vehicle)
        if state is not None:
            state.last_alarm = now
            state.clean = 0

    def context_changed_since(self, vehicle, time):
        """Whether a later observed motion context supersedes a cached reading."""
        return self._states[vehicle].motion_since > time + TIME_EPSILON

    def tick(self, now, collector, *, defenses_available, unsafe_sources):
        for vehicle, record in collector.vehicles.items():
            state = self._states[vehicle]
            context = motion_context(record.motion) if record.since is not None else None
            if state.motion != context:
                state.motion, state.motion_since, state.clean = context, now, 0
            if context is None:
                self.latest.pop(vehicle, None)
            elif not defenses_available or vehicle in unsafe_sources:
                self.flag(now, vehicle)
        if now + TIME_EPSILON < self._next_sample:
            return False
        self._next_sample = now + self.seconds
        candidates = []
        for vehicle, record in collector.vehicles.items():
            if record.since is None:
                continue
            snapshot = collector.snapshot(vehicle, now)
            sample = prepare_observation(vehicle, snapshot)
            state = self._states[vehicle]
            reading = transform(sample, self.frozen or self.references,
                                context_stable=state.motion_since <= sample.start + TIME_EPSILON)
            reading["observed_seconds"] = snapshot["windows"]["medium"]["observed_seconds"]
            reason = "frozen_evaluation" if self.frozen is not None else self._screen(sample, state)
            reading["admission"] = reason
            self.latest[vehicle] = reading
            if reason == "eligible":
                candidates.append(sample)
        # Transform and screen the entire batch against the earlier reference.
        for sample in candidates:
            stored = self.references.admit(sample)
            self.latest[sample.vehicle]["admission"] = "admitted" if stored else "contribution_limit"
        return True

    def _screen(self, sample, state):
        if state.last_window is not None:
            gap = sample.start - state.last_window
            if gap < -TIME_EPSILON:
                return "overlapping_window"
            if gap > sample.seconds:
                state.clean = 0
        state.last_window = sample.time
        if state.category != sample.context.category:
            state.category, state.clean = sample.context.category, 0
        if sample.suspicious_safety:
            self.flag(sample.time, sample.vehicle)

        reason = self._rejection(sample, state)
        if reason:
            state.clean = 0
            return reason
        state.clean = min(state.clean + 1, self.settings.clean_windows)
        return "eligible" if state.clean >= self.settings.clean_windows else "admission_delay"

    def _rejection(self, sample, state):
        if not sample.eligible_quality:
            return "invalid_window"
        if state.last_alarm > sample.start - sample.seconds + TIME_EPSILON:
            return "recent_security_evidence"
        if not sample.context.rsu or state.motion_since > sample.start + TIME_EPSILON:
            return "unstable_context"
        if sample.consistent < 2:
            return "insufficient_consistency_evidence"
        pps, bytes_per_second = sample.raw[:2]
        if pps is None or bytes_per_second is None:
            return "missing_volume"
        if pps > self.settings.bootstrap_pps or bytes_per_second > self.settings.bootstrap_bytes_per_second:
            return "volume_guard"
        if not self.references.passes_anchor(sample):
            return "pinned_reference_guard"
        return None
