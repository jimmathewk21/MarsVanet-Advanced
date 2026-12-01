"""Immutable contracts and experimental settings for behavioral doubt."""
from dataclasses import dataclass

from backend.security.m2_traffic.evidence import TrafficEvidence


DOUBT_SCHEMA = "marsnet.behavioral_doubt.v1"


@dataclass(frozen=True, slots=True)
class DoubtSettings:
    m2_min_coverage: float = 1.0
    m2_reference_scopes: tuple[str, ...] = ("local", "regional")
    physical_max_age: float = 5.0
    physical_capacity: int = 16
    min_comparable_checks: int = 2
    evaluation_interval: float = 1.0

    def __post_init__(self):
        for name, low, high in (
            ("m2_min_coverage", 0, 1), ("physical_max_age", .1, 120),
            ("evaluation_interval", .1, 120),
        ):
            value = getattr(self, name)
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}")
        scopes = self.m2_reference_scopes
        if (type(scopes) is not tuple or not scopes
                or any(scope not in ("local", "regional", "global") for scope in scopes)
                or len(scopes) != len(set(scopes))):
            raise ValueError("Expected distinct M2 reference scopes")
        if (type(self.physical_capacity) is not int or type(self.min_comparable_checks) is not int
                or not 1 <= self.min_comparable_checks <= self.physical_capacity <= 128):
            raise ValueError("Expected 1 <= min_comparable_checks <= physical_capacity <= 128")


@dataclass(frozen=True, slots=True)
class PhysicalObservation:
    kind: str
    received_at: float
    report_time: float | None
    anchor_time: float | None = None
    severity: float | None = None
    source_reason: str | None = None

    def fresh(self, now, max_age):
        return (0 <= now - self.received_at <= max_age
                and (self.report_time is None or now - self.report_time <= max_age))


@dataclass(frozen=True, slots=True)
class FamilyScore:
    score: float | None
    reason_codes: tuple[str, ...]

    @property
    def usable(self):
        return self.score is not None


@dataclass(frozen=True, slots=True)
class DoubtResult:
    schema: str
    run_id: int
    vehicle_id: str
    presence_episode: int
    presence_started_at: float
    evaluated_at: float
    rsu: str | None
    region: str | None
    trust_mode: str
    m2: FamilyScore
    m3: FamilyScore
    behavioral_doubt: float | None
    diagnostic_mean: float | None
    sensitivity_interval: tuple[float, float]
    evidence_gap: float
    traffic_evidence: TrafficEvidence | None
    reference_age_seconds: float | None
    physical_observations: tuple[PhysicalObservation, ...]
    physical_diagnostic: PhysicalObservation | None
