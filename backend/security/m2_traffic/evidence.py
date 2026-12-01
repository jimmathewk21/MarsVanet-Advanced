"""Optional structured M2 observations. Readers cannot alter mitigation state."""
from dataclasses import dataclass
from math import isfinite

from .preprocessing import FEATURES, SCHEMA as FEATURE_SCHEMA, TIME_EPSILON, Context

EVIDENCE_SCHEMA = "marsnet.m2.evidence.v1"
WINDOW = "medium"

HEURISTIC_CODES = {
    "outgoing_pps": "ELEVATED_PACKET_RATE",
    "outgoing_Bps": "ELEVATED_BYTE_RATE",
    "outgoing_burstiness": "UNUSUAL_BURSTINESS",
    "outgoing_peer_share": "DESTINATION_CONCENTRATION",
}
REFERENCE_CODES = {
    "insufficient_reference": "INSUFFICIENT_BASELINE",
    "stale_reference": "STALE_REFERENCE",
    "overlaps_fit_period": "OVERLAPS_FIT_PERIOD",
    "context_transition": "CONTEXT_TRANSITION",
    "invalid_features": "INVALID_MEASUREMENTS",
}


@dataclass(frozen=True, slots=True)
class EvidenceSettings:
    deviation_threshold: float = .5

    def __post_init__(self):
        if (type(self.deviation_threshold) not in (int, float)
                or not 0 < self.deviation_threshold <= 1):
            raise ValueError("Evidence deviation threshold must be in (0, 1]")


@dataclass(frozen=True, slots=True)
class FeatureEvidence:
    name: str
    unit: str
    scale: str
    raw: float | None
    preprocessed: float | None
    standardized: float | None
    deviation: float | None
    missing: bool
    invalid: bool
    baseline_sample_sufficient: bool


@dataclass(frozen=True, slots=True)
class BaselineEvidence:
    version: str
    selection: str
    scope: str | None
    key: tuple | None
    sample_count: int | None
    distinct_vehicles: int | None
    context_coverage: int | None
    updated_at: float | None
    age_seconds: float | None


@dataclass(frozen=True, slots=True)
class EvidenceQuality:
    observation: str
    observed_seconds: float
    coverage: float
    complete: bool
    truncated: bool
    valid: bool
    context_stable: bool
    baseline_available: bool
    missing_features: tuple[str, ...]
    invalid_features: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TrafficEvidence:
    evidence_id: str
    evidence_schema: str
    feature_schema: str
    vehicle: str
    window: str
    time: float
    window_start: float
    window_end: float
    window_seconds: float
    context: Context
    m2_state: str
    quality: EvidenceQuality
    baseline: BaselineEvidence
    features: tuple[FeatureEvidence, ...]
    reason_codes: tuple[str, ...]
    heuristic_codes: tuple[str, ...]


def evidence_from_reading(evidence_id, reading, m2_state, settings):
    width = reading["window_seconds"]
    now = reading["time"]
    coverage = reading["observed_seconds"]
    values = reading["features"]
    fields = tuple(
        FeatureEvidence(
            field.name, field.unit, values[field.name]["scale"], values[field.name]["raw"],
            field.scale(values[field.name]["raw"]) if values[field.name]["raw"] is not None else None,
            values[field.name]["standardized"], values[field.name]["deviation"],
            values[field.name]["missing"], values[field.name]["invalid"],
            values[field.name]["sample_sufficient"],
        )
        for field in FEATURES
    )
    row = reading["baseline"]
    quality = EvidenceQuality(
        reading["quality"], coverage, min(1.0, coverage / width),
        reading["quality"] == "complete", reading["truncated"], reading["valid"],
        reading["context_stable"], row is not None,
        tuple(field.name for field in fields if field.missing),
        tuple(field.name for field in fields if field.invalid),
    )
    baseline = BaselineEvidence(
        reading["reference_version"], reading["reference_reason"], row.key[0] if row else None,
        row.key if row else None, row.count if row else None, row.vehicles if row else None,
        row.context_coverage if row else None, row.last_update if row else None,
        reading["baseline_age_seconds"],
    )
    reasons = []
    mapped = REFERENCE_CODES.get(baseline.selection)
    if mapped:
        reasons.append(mapped)
    if quality.truncated:
        reasons.append("TRUNCATED_WINDOW")
    elif not quality.complete:
        reasons.append("INCOMPLETE_OBSERVATION")
        if quality.observation == "warming_up":
            reasons.append("COLD_START")
    if quality.invalid_features and "INVALID_MEASUREMENTS" not in reasons:
        reasons.append("INVALID_MEASUREMENTS")
    if quality.missing_features:
        reasons.append("MISSING_FEATURES")
    if baseline.scope in ("regional", "global"):
        reasons.append(f"{baseline.scope.upper()}_BASELINE_FALLBACK")
    heuristics = tuple(
        HEURISTIC_CODES[field.name] for field in fields
        if field.name in HEURISTIC_CODES and field.deviation is not None
        and field.deviation >= settings.deviation_threshold
    )
    return TrafficEvidence(
        evidence_id, EVIDENCE_SCHEMA, FEATURE_SCHEMA, reading["vehicle"], WINDOW, now,
        max(0.0, now-width), now, width, reading["context"], m2_state,
        quality, baseline, fields, tuple(reasons), heuristics,
    )


class EvidenceStore:
    """One immutable result per active vehicle and supported window."""
    def __init__(self, settings):
        self.settings = settings
        self.generation = 0
        self._sequence = 0
        self._latest = {}

    def clear(self):
        self.generation += 1
        self._sequence = 0
        self._latest.clear()

    def tick(self, collector, preprocessing, vehicles, *, sampled, m2_enabled):
        for vehicle in tuple(self._latest):
            record = collector.vehicles[vehicle]
            entry = self._latest[vehicle]
            if (record.since is None or record.since > entry.time
                    or record.motion["rsu"] != entry.context.rsu
                    or (record.motion["zone"] if record.motion["zone"] != "fallback" else None)
                    != entry.context.region):
                del self._latest[vehicle]
        if sampled:
            for vehicle, reading in preprocessing.latest.items():
                self._sequence += 1
                key = f"m2-{self.generation}-{self._sequence}"
                stage = vehicles[vehicle].m2_stage if m2_enabled else "DISABLED"
                self._latest[vehicle] = evidence_from_reading(key, reading, stage, self.settings)

    def latest(self, vehicle, window, now):
        entry = self._latest.get(vehicle)
        if (entry is not None and window == entry.window and isfinite(now)
                and 0 <= now-entry.time <= entry.window_seconds + TIME_EPSILON):
            return entry
