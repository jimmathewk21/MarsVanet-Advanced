"""Isolated Stage 6 regional Beta evidence prototype. The server never imports it."""
from collections import defaultdict
from dataclasses import dataclass

from backend.security.stage5.evidence import clip, number
from backend.security.stage5.region import Incident, MAX_REGIONS, Regions


@dataclass(frozen=True, slots=True)
class Coverage:
    observed: int
    comparable: int
    stability_sum: float

    def validate(self, associated):
        if (type(self.observed) is not int or type(self.comparable) is not int
                or not 0 <= self.comparable <= self.observed <= associated
                or not number(self.stability_sum, 0, self.comparable)):
            raise ValueError("Invalid regional coverage aggregate")


@dataclass(slots=True)
class Moments:
    time: float = 0.
    covered_hours: float = 0.
    comparable_hours: float = 0.
    stability_hours: float = 0.
    attacks: float = 0.
    repeats: float = 0.
    last_observed: float | None = None
    last_attack: float | None = None

    def age(self, now, horizon):
        factor = 2**(-(now-self.time)/horizon)
        self.covered_hours *= factor
        self.comparable_hours *= factor
        self.stability_hours *= factor
        self.attacks *= factor
        self.repeats *= factor
        self.time = now


@dataclass(frozen=True, slots=True)
class BetaInputs:
    schema: str
    region: str
    revision: int
    published_at: float
    attack_rate_per_1000_vehicle_hours: float | None
    normalized_attack_rate: float | None
    mean_attack_severity: float | None
    attack_recurrence: float | None
    observation_coverage: float | None
    behavioral_stability: float | None
    reason: str


class RegionalBetaStudy(Regions):
    """A ledger for explicit attack adjudications and compatible coverage only."""
    def __init__(self, settings, authorities):
        super().__init__(settings, authorities)
        self.moments = defaultdict(Moments)
        self.attack_watermark = {}
        self.results = {}
        self.last_tick = 0.
        self.last_admission = 0.

    def admit(self, authority, incident, now, *, attack_adjudicated=False):
        if (attack_adjudicated is not True or type(incident) is not Incident
                or not number(now, max(self.last_tick, self.last_admission), 1e9)
                or incident.observed < self.attack_watermark.get(incident.region, 0.)):
            return False
        if not super().admit(authority, incident, now):
            return False
        self.attack_watermark[incident.region] = incident.observed
        self.last_admission = now
        return True

    def accrue(self, counts, now, elapsed, *, coverage=None):
        if not number(now, self.last_tick, 1e9) or not number(elapsed, 0., now-self.last_tick+1e-8):
            raise ValueError("Coverage intervals must be monotonic and nonoverlapping")
        coverage = coverage or {}
        if (len(counts) > MAX_REGIONS or any(type(n) is not int or not 0 <= n <= 128 for n in counts.values())
                or sum(counts.values()) > 128 or not coverage.keys() <= counts.keys()):
            raise ValueError("Coverage must be scoped to the bounded association cohort")
        for region, row in coverage.items():
            row.validate(counts.get(region, 0))
        for due, incident in self.pending:
            if due > now:
                break
            row = self.moments[incident.region]
            row.age(now, self.settings.region_half_life)
            weight = 2**(-(now-incident.observed)/self.settings.region_half_life)
            row.attacks += weight
            if row.last_attack is not None and 0 < incident.observed-row.last_attack <= self.settings.region_half_life:
                row.repeats += weight
            row.last_attack = incident.observed
        super().accrue(counts, now, elapsed)
        for region, sample in coverage.items():
            if region not in self.cells or not sample.observed or not elapsed:
                continue
            row = self.moments[region]
            row.age(now, self.settings.region_half_life)
            row.covered_hours += sample.observed*elapsed/3600
            row.comparable_hours += sample.comparable*elapsed/3600
            row.stability_hours += sample.stability_sum*elapsed/3600
            row.last_observed = now
        self.last_tick = now

    def publish(self, now):
        if now != self.last_tick:
            raise ValueError("Publish at the latest exposure tick")
        revision = self.revision
        super().publish(now)
        if self.revision == revision:
            return
        for region, cell in self.cells.items():
            row = self.moments[region]
            row.age(now, self.settings.region_half_life)
            cov = clip(row.covered_hours/cell.exposure) if cell.exposure >= self.settings.exposure_floor_hours else None
            fresh = row.last_observed is not None and now-row.last_observed <= self.settings.region_interval
            ready = fresh and cov is not None and cov >= self.settings.coverage_min
            rate = 1000*row.attacks/cell.exposure if ready else None
            severity = clip(cell.incidents/row.attacks) if ready and row.attacks >= 1. else None
            recurrence = clip(row.repeats/row.attacks) if ready and row.attacks >= 2. else None
            stability = (clip(row.stability_hours/row.comparable_hours)
                         if ready and row.comparable_hours >= self.settings.exposure_floor_hours else None)
            reason = ("AVAILABLE" if all(value is not None for value in (rate, severity, recurrence, stability))
                      else "INSUFFICIENT_ATTACK_OR_STABILITY_SUPPORT" if ready else "COVERAGE_UNAVAILABLE_OR_INSUFFICIENT")
            self.results[region] = BetaInputs("marsnet.stage6.regional-beta.inputs.v1", region, self.revision, now,
                                             rate, rate/(rate+1000) if rate is not None else None,
                                             severity, recurrence, cov, stability, reason)


def compare_coverage(beta, adjustment, inputs):
    """Compare placement only while holding an external adjustment fixed."""
    if not number(beta, .02, .25) or not number(adjustment, 0, 1):
        raise ValueError("Invalid bounded recovery comparison")
    if inputs.reason != "AVAILABLE":
        return dict(coverage_gate=beta, coverage_weight=beta, status="DETERMINISTIC_FALLBACK")
    return dict(coverage_gate=clip(beta*(1-adjustment), .02, .25),
                coverage_weight=clip(beta*(1-adjustment*inputs.observation_coverage), .02, .25),
                status="PLACEMENT_ONLY")
