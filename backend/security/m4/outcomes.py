"""Immutable internal outcome and observability contracts for Stage 4F."""
from dataclasses import dataclass

from backend.security.verification.models import EligibilityRoute, PriorityLane

from .assessment import Assessment
from .claims import ClaimKey
from .sessions import LiveVerificationSettings, SessionView

OUTCOME_SCHEMA = "marsnet.verification_outcome.v1"
SNAPSHOT_SCHEMA = "marsnet.live_verification_snapshot.v1"


@dataclass(frozen=True, slots=True)
class VerificationOutcome:
    schema: str
    session: SessionView
    completed_at: float
    disposition: str
    assessment: Assessment | None
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HandoffDisposition:
    candidate_id: int
    run_id: int
    vehicle_id: str
    presence_episode: int
    route: EligibilityRoute
    lane: PriorityLane
    received_at: float
    disposition: str
    claim_key: ClaimKey | None = None
    session_id: str | None = None


@dataclass(frozen=True, slots=True)
class VerificationSnapshot:
    schema: str
    run_id: int
    now: float
    settings: LiveVerificationSettings
    live_session_count: int
    outstanding_queries: int
    sessions: tuple[SessionView, ...]
    recent_handoffs: tuple[HandoffDisposition, ...]
    recent_outcomes: tuple[VerificationOutcome, ...]
    counters: tuple[tuple[str, int], ...]
    query_offers_in_window: int
    offered_bytes_in_window: int
    accepted_reply_bytes_in_window: int
