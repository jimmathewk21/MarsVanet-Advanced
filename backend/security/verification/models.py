"""Typed Stage 3C contracts for the trusted in-process integration boundary."""
from dataclasses import dataclass
from enum import Enum
from math import isfinite


CANDIDATE_SCHEMA = "marsnet.verification_candidate.v1"
SNAPSHOT_SCHEMA = "marsnet.verification_scheduler.v1"


class ClaimImportance(str, Enum):
    ORDINARY = "ordinary"
    CRITICAL = "critical"


class EligibilityRoute(str, Enum):
    CRITICAL_CLAIM = "critical_claim"
    ELEVATED_DOUBT = "elevated_doubt"
    LOW_DOUBT_AUDIT = "low_doubt_audit"


class PriorityLane(str, Enum):
    CRITICAL = "critical"
    BEHAVIORAL = "behavioral"
    AUDIT = "audit"


class CandidateKind(str, Enum):
    CLAIM_REQUEST = "claim_request"
    VEHICLE_ADVISORY = "vehicle_advisory"


def _identifier(value):
    return type(value) is str and 0 < len(value) <= 128 and bool(value.strip())


@dataclass(frozen=True, slots=True)
class VerificationSettings:
    elevated_threshold: float = .70
    elevated_observations: int = 2
    low_doubt_threshold: float = .20
    audit_probability: float = .05
    audit_interval: float = 15.0
    audit_seed: int | None = None
    pending_capacity: int = 24
    pending_per_vehicle: int = 2
    budget_interval: float = 5.0
    dispatch_budget: int = 4
    dispatch_per_vehicle: int = 1
    audit_budget: int = 1
    candidate_lifetime: float = 10.0
    claim_history_per_vehicle: int = 16
    claim_authorities: tuple[str, ...] = ()

    def __post_init__(self):
        for name, low, high in (
            ("elevated_threshold", 0, 1), ("low_doubt_threshold", 0, 1),
            ("audit_probability", 0, 1), ("audit_interval", .1, 3600),
            ("budget_interval", .1, 3600), ("candidate_lifetime", .1, 3600),
        ):
            value = getattr(self, name)
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}")
        for name, low, high in (
            ("elevated_observations", 1, 16), ("pending_capacity", 1, 512),
            ("pending_per_vehicle", 1, self.pending_capacity), ("dispatch_budget", 1, 128),
            ("dispatch_per_vehicle", 1, self.dispatch_budget), ("audit_budget", 0, self.dispatch_budget),
            ("claim_history_per_vehicle", 1, 128),
        ):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}")
        if self.low_doubt_threshold >= self.elevated_threshold:
            raise ValueError("Low doubt threshold must be below the elevated threshold")
        if self.audit_seed is not None and type(self.audit_seed) is not int:
            raise ValueError("audit_seed must be an integer")
        if (type(self.claim_authorities) is not tuple or len(self.claim_authorities) > 32
                or any(not _identifier(authority) for authority in self.claim_authorities)
                or len(set(self.claim_authorities)) != len(self.claim_authorities)):
            raise ValueError("Expected distinct claim authority identifiers")


@dataclass(frozen=True, slots=True)
class ClaimScope:
    rsu: str | None = None
    region: str | None = None

    def __post_init__(self):
        if any(value is not None and not _identifier(value) for value in (self.rsu, self.region)):
            raise ValueError("Invalid claim context")

    def applies(self, rsu, region):
        return (self.rsu is None or self.rsu == rsu) and (self.region is None or self.region == region)


@dataclass(frozen=True, slots=True)
class ClaimObservation:
    run_id: int
    vehicle_id: str
    presence_episode: int
    claim_id: str
    importance: ClaimImportance
    observed_at: float
    expires_at: float
    scope: ClaimScope = ClaimScope()

    def __post_init__(self):
        if (type(self.run_id) is not int or self.run_id < 0
                or type(self.presence_episode) is not int or self.presence_episode < 1
                or not _identifier(self.vehicle_id) or not _identifier(self.claim_id)
                or type(self.importance) is not ClaimImportance or type(self.scope) is not ClaimScope):
            raise ValueError("Invalid claim identity, importance or scope")
        if (any(type(value) not in (int, float) or not isfinite(value)
                for value in (self.observed_at, self.expires_at))
                or not 0 <= self.observed_at < self.expires_at):
            raise ValueError("Expected finite claim observation time before expiry")


@dataclass(frozen=True, slots=True)
class IndependentConflictEvidence:
    """Reserved future input type. Stage 3C has no conflict eligibility route."""
    claim: ClaimObservation
    source_evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EvidenceReference:
    family: str
    identity: str
    observed_from: float
    observed_at: float
    expires_at: float
    reported_at: float | None = None

    @property
    def sequence_time(self):
        return self.reported_at if self.reported_at is not None else self.observed_at


@dataclass(frozen=True, slots=True)
class VerificationCandidate:
    schema: str
    candidate_id: int
    kind: CandidateKind
    run_id: int
    vehicle_id: str
    presence_episode: int
    claim_id: str | None
    claim_scope: ClaimScope | None
    observed_at: float
    evaluated_at: float
    evidence_refs: tuple[EvidenceReference, ...]
    behavioral_doubt: float | None
    evidence_gap: float
    family_support: tuple[str, ...]
    route: EligibilityRoute
    lane: PriorityLane
    priority_basis: str
    basis_score: float | None
    audit_interval_index: int | None
    dedup_key: tuple[int, str, int, EligibilityRoute, str | None]
    created_at: float
    expires_at: float
    reason_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SchedulerDecision:
    time: float
    outcome: str
    reason: str
    vehicle_id: str
    route: EligibilityRoute
    candidate_id: int | None = None


@dataclass(frozen=True, slots=True)
class SchedulerSnapshot:
    schema: str
    run_id: int
    time: float
    pending: tuple[VerificationCandidate, ...]
    totals: tuple[tuple[str, int], ...]
    recent_decisions: tuple[SchedulerDecision, ...]
    budget_interval_index: int
    dispatches_in_interval: int
    audits_in_interval: int
