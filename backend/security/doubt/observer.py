"""Run-local observation state. The simulator owns synchronization."""
from collections import deque
from dataclasses import dataclass

from backend.security.m2_traffic.preprocessing import TIME_EPSILON

from .models import DOUBT_SCHEMA, DoubtResult, DoubtSettings, PhysicalObservation
from .score import aggregate, physical_score, traffic_score


# The current M3 checker exposes semantic reasons as strings.
ABSOLUTE_VIOLATION = "Reported speed exceeds allowed range"
TEMPORAL_VIOLATIONS = ("Implausible vehicle displacement", "Implausible acceleration")
REPORT_CLOCK_TOLERANCE = .000051


@dataclass(slots=True)
class _Presence:
    episode: int
    started_at: float
    checks: deque[PhysicalObservation]
    watermark: float | None = None
    accepted_anchor: float | None = None
    diagnostic: PhysicalObservation | None = None
    result: DoubtResult | None = None


class DoubtObserver:
    def __init__(self, settings: DoubtSettings):
        self.settings = settings
        self._active: dict[str, _Presence] = {}
        self.begin_run(0)

    def begin_run(self, run_id: int):
        self.run_id = run_id
        self._active.clear()
        self._sequence = 0
        self._next_evaluation = 0.0
        self._reconnected_at: float | None = None

    def sync_presence(self, vehicles: tuple[str, ...], now: float):
        active = set(vehicles)
        for vehicle_id in self._active.keys() - active:
            del self._active[vehicle_id]
        for vehicle_id in vehicles:
            if vehicle_id not in self._active:
                self._sequence += 1
                self._active[vehicle_id] = _Presence(
                    self._sequence, now, deque(maxlen=self.settings.physical_capacity))

    def clear_physical(self):
        for state in self._active.values():
            state.checks.clear()
            state.watermark = state.accepted_anchor = state.diagnostic = state.result = None

    def reconnect(self, now):
        self._reconnected_at = now
        for state in self._active.values():
            state.result = None

    def due(self, now):
        if now + TIME_EPSILON < self._next_evaluation:
            return False
        self._next_evaluation = now + self.settings.evaluation_interval
        return True

    def cached(self, vehicle_id, now):
        state = self._active.get(vehicle_id)
        if state and state.result and state.result.evaluated_at == now:
            return state.result
        return None

    def capture_diagnostic(self, vehicle_id, now, kind, report_time=None, *, source_reason=None):
        state = self._active.get(vehicle_id)
        if state is not None:
            state.diagnostic = PhysicalObservation(kind, now, report_time, source_reason=source_reason)
            state.result = None

    def capture_check(self, vehicle_id, now, report_time, anchor_time, *, consistent, reason, severity):
        state = self._active.get(vehicle_id)
        if state is None:
            return
        if not 0 <= report_time <= now + REPORT_CLOCK_TOLERANCE:
            self.capture_diagnostic(vehicle_id, now, "INVALID_TIMESTAMP", report_time)
            return
        if state.watermark is not None and report_time <= state.watermark:
            kind = "DUPLICATE_REPORT" if report_time == state.watermark else "OLDER_REPORT"
            self.capture_diagnostic(vehicle_id, now, kind, report_time)
            return
        if now - report_time > self.settings.physical_max_age:
            self.capture_diagnostic(vehicle_id, now, "STALE_REPORT", report_time)
            return
        if report_time < state.started_at - REPORT_CLOCK_TOLERANCE:
            self.capture_diagnostic(vehicle_id, now, "PRIOR_PRESENCE_REPORT", report_time)
            return
        state.watermark = report_time
        eligible_anchor = (anchor_time is not None and state.accepted_anchor == anchor_time
                           and 0 < report_time - anchor_time <= self.settings.physical_max_age)
        if consistent:
            state.accepted_anchor = report_time

        if reason == ABSOLUTE_VIOLATION:
            kind = "ABSOLUTE_PHYSICAL_VIOLATION"
        elif eligible_anchor and (consistent or reason in TEMPORAL_VIOLATIONS):
            kind = "COMPARABLE_PASS" if consistent else "TEMPORAL_PHYSICAL_VIOLATION"
        elif reason == "Non-increasing timestamp":
            kind = "INVALID_TIMESTAMP"
        elif anchor_time is None:
            kind = "FIRST_PHYSICAL_OBSERVATION"
        else:
            kind = "PHYSICAL_ANCHOR_UNAVAILABLE"
        accepted = kind in ("COMPARABLE_PASS", "ABSOLUTE_PHYSICAL_VIOLATION",
                            "TEMPORAL_PHYSICAL_VIOLATION")
        item = PhysicalObservation(kind, now, report_time, anchor_time,
                                   severity=severity if accepted else None, source_reason=reason)
        if accepted:
            state.checks.append(item)
        else:
            state.diagnostic = item
        state.result = None

    def evaluate(self, vehicle_id, now, *, traffic, traffic_status, reference_max_age,
                 rsu, region, trust_mode, m3_enabled, publish=False):
        state = self._active.get(vehicle_id)
        if state is None:
            return None
        if traffic is not None:
            if self._reconnected_at == now:
                # The next successful substep reconciles the Stage 2 motion context.
                traffic, traffic_status = None, "reconnect_context_pending"
            elif traffic.window_start + TIME_EPSILON < state.started_at:
                traffic, traffic_status = None, "prior_presence_window"
        reference_age = (now - traffic.baseline.updated_at
                         if traffic is not None and traffic.baseline.updated_at is not None else None)
        max_age = self.settings.physical_max_age
        fresh = tuple(item for item in state.checks if item.fresh(now, max_age))
        diagnostic = state.diagnostic
        if diagnostic is not None and not 0 <= now - diagnostic.received_at <= max_age:
            diagnostic = None
        m2 = traffic_score(traffic, traffic_status, reference_age, reference_max_age, self.settings)
        m3 = physical_score(fresh, bool(state.checks), diagnostic, self.settings, m3_enabled)
        doubt, mean, interval, gap = aggregate(m2, m3)
        result = DoubtResult(
            DOUBT_SCHEMA, self.run_id, vehicle_id, state.episode, state.started_at, now, rsu, region, trust_mode,
            m2, m3, doubt, mean, interval, gap, traffic, reference_age, fresh, diagnostic,
        )
        if publish:
            state.result = result
        return result
