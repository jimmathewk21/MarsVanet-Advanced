"""Versioned immutable inputs and outputs for experimental M4 assessment."""
from dataclasses import dataclass
from enum import Enum

from .claims import ClaimKey, identifier, integer, number
from .observations import CaptureKey, EvidenceScope, Observation

ASSESSMENT_SCHEMA = "marsnet.corroboration_assessment.v1"
MAX_OBSERVATIONS = 128


class Method(str, Enum):
    UNWEIGHTED = "unweighted"
    REPUTATION = "reputation_weighted"
    GROUPED = "grouped_quality_weighted"


class Disposition(str, Enum):
    DIAGNOSTIC_ONLY = "DIAGNOSTIC_ONLY"
    NON_ASSESSABLE = "NON_ASSESSABLE"
    CORROBORATED = "CORROBORATED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT = "INCONCLUSIVE_INSUFFICIENT"
    CONFLICT = "INCONCLUSIVE_CONFLICT"
    UNSTABLE = "INCONCLUSIVE_UNSTABLE"


class LineageKind(str, Enum):
    CAPTURE_CHAIN = "capture_chain"
    SENSOR_INSTALLATION = "sensor_installation"


@dataclass(frozen=True, slots=True)
class LineageLink:
    """Trusted provenance annotation; an observation cannot supply this on the wire."""
    root: CaptureKey
    kind: LineageKind
    lineage_id: str

    def __post_init__(self):
        if type(self.root) is not CaptureKey or type(self.kind) is not LineageKind:
            raise ValueError("Invalid lineage kind or capture root")
        integer(self.root.run_id)
        integer(self.root.episode, 1)
        for value in (self.root.source_id, self.root.capture_id, self.lineage_id):
            identifier(value)


@dataclass(frozen=True, slots=True)
class BehavioralTrust:
    run_id: int
    source_id: str
    episode: int
    mode: str
    reputation: float
    confidence: float | None
    sampled_at: float
    provenance: str

    def __post_init__(self):
        integer(self.run_id)
        integer(self.episode, 1)
        identifier(self.source_id)
        identifier(self.provenance)
        number(self.sampled_at, 0, 1e9)
        number(self.reputation, 0, 1)
        if self.mode not in ("legacy", "adaptive") or (self.mode == "legacy" and self.confidence is not None):
            raise ValueError("Legacy trust has no adaptive confidence")
        if self.confidence is not None:
            number(self.confidence, 0, 1)


@dataclass(frozen=True, slots=True)
class DecisionGates:
    min_strength: float = 1.20
    min_groups: int = 2
    min_effective_groups: float = 1.80
    max_group_share: float = .67
    min_direction: float = .60
    max_conflict: float = .35
    min_stability: float = .20
    min_full_coverage_groups: int = 1

    def __post_init__(self):
        number(self.min_strength, 0, MAX_OBSERVATIONS)
        number(self.min_effective_groups, 1, MAX_OBSERVATIONS)
        for value in (self.max_group_share, self.min_direction, self.max_conflict, self.min_stability):
            number(value, 0, 1)
        if not 2 <= integer(self.min_groups) <= MAX_OBSERVATIONS:
            raise ValueError("At least two groups are required for decisions")
        if not 1 <= integer(self.min_full_coverage_groups) <= MAX_OBSERVATIONS:
            raise ValueError("Expected applicable full-coverage groups")


@dataclass(frozen=True, slots=True)
class CorroborationSettings:
    version: str = "marsnet.m4.experimental.v1"
    freshness_horizon: float = 12.0
    trust_max_age: float = 10.0
    gates: DecisionGates | None = DecisionGates()

    def __post_init__(self):
        identifier(self.version)
        number(self.freshness_horizon, .01, 30)
        number(self.trust_max_age, .01, 30)
        if self.gates is not None and type(self.gates) is not DecisionGates:
            raise ValueError("Expected decision gates or diagnostic mode")


@dataclass(frozen=True, slots=True)
class EvidenceUse:
    observation: Observation | None
    reason: str
    direction: int | None = None
    freshness: float | None = None
    full_coverage: bool = False


@dataclass(frozen=True, slots=True)
class EvidenceGroup:
    roots: tuple[CaptureKey, ...]
    representative: CaptureKey
    grouping_reasons: tuple[str, ...]
    lineage: tuple[LineageLink, ...]
    direction: int
    quality: float
    freshness: float
    weight: float
    full_coverage: bool
    disputed: bool


@dataclass(frozen=True, slots=True)
class MethodVote:
    root: CaptureKey
    direction: int
    weight: float | None
    trust: BehavioralTrust | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class MethodResult:
    direction: float | None
    strength: float | None
    votes: tuple[MethodVote, ...]
    unavailable_reasons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GroupDiagnostics:
    direction: float | None
    strength: float
    positive_mass: float
    negative_mass: float
    conflict: float | None
    effective_groups: float | None
    leave_one_out: tuple[float, float] | None
    largest_weight_share: float | None
    positive_groups: int
    negative_groups: int
    disputed_groups: int
    full_coverage_groups: int
    partial_coverage_groups: int


@dataclass(frozen=True, slots=True)
class EvidenceCounts:
    raw: int
    eligible: int
    distinct_roots: int
    groups: int
    unknown: int
    excluded: int
    exclusions: tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class GateResult:
    name: str
    passed: bool
    on_failure: Disposition


@dataclass(frozen=True, slots=True)
class Assessment:
    schema: str
    claim_key: ClaimKey
    evaluated_at: float
    method: Method
    method_version: str
    settings: CorroborationSettings
    scope: EvidenceScope | None
    evidence: tuple[EvidenceUse, ...]
    groups: tuple[EvidenceGroup, ...]
    counts: EvidenceCounts
    result: MethodResult | None
    diagnostics: GroupDiagnostics | None
    gates: tuple[GateResult, ...]
    disposition: Disposition
    reasons: tuple[str, ...]
