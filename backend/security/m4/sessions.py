"""Versioned live verification settings, session and query views."""
from dataclasses import dataclass
from enum import Enum

from backend.security.verification.models import EligibilityRoute, PriorityLane

from .assessment import CorroborationSettings, Method
from .claims import ClaimKey, identifier, number
from .observations import CaptureKey
from .transport import MAX_QUERY_BYTES, MAX_REPLY_BYTES

SESSION_SCHEMA = "marsnet.verification_session.v1"
WINDOW_SECONDS = 5.0


class SessionState(str, Enum):
    CREATED = "CREATED"
    PASSIVE_EVALUATION = "PASSIVE_EVALUATION"
    ACTIVE_COLLECTION = "ACTIVE_COLLECTION"
    AWAITING_RESPONSES = "AWAITING_RESPONSES"
    REASSESSMENT = "REASSESSMENT"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class LiveVerificationSettings:
    version: str = "marsnet.m4.live.experimental.v1"
    method: Method = Method.GROUPED
    assessment: CorroborationSettings = CorroborationSettings()
    sessions: int = 6
    queries_per_session: int = 4
    queries_per_window: int = 12
    offer_bytes_per_window: int = 12 * (MAX_QUERY_BYTES + MAX_REPLY_BYTES)
    accepted_reply_bytes_per_window: int = 12 * MAX_REPLY_BYTES
    assessments_per_tick: int = 2
    recent_outcomes: int = 32
    recent_handoffs: int = 32
    max_duration: float = 5.0
    query_timeout: float = 1.0
    reply_delay: float = .1
    minimum_active_window: float = .2

    def __post_init__(self):
        identifier(self.version)
        if (type(self.method) is not Method or type(self.assessment) is not CorroborationSettings
                or self.assessment.gates is None):
            raise ValueError("Live verification requires a selected method and decision gates")
        for value, ceiling in ((self.sessions, 6), (self.queries_per_session, 4), (self.queries_per_window, 12),
                               (self.offer_bytes_per_window, 12 * (MAX_QUERY_BYTES + MAX_REPLY_BYTES)),
                               (self.accepted_reply_bytes_per_window, 12 * MAX_REPLY_BYTES),
                               (self.assessments_per_tick, 2), (self.recent_outcomes, 64),
                               (self.recent_handoffs, 64)):
            if type(value) is not int or not 1 <= value <= ceiling:
                raise ValueError("Invalid live verification resource limit")
        number(self.max_duration, .01, 30)
        number(self.query_timeout, .01, min(5, self.max_duration))
        number(self.minimum_active_window, .01, self.query_timeout)
        number(self.reply_delay, .001, self.minimum_active_window)


@dataclass(frozen=True, slots=True)
class QueryView:
    query_id: str
    witness_id: str
    episode: int
    offered_at: float
    deadline: float
    query_bytes: int
    delivery: str
    reply_bytes: int = 0
    reply: str | None = None
    observation_statuses: tuple[str, ...] = ()
    reply_delivery: str | None = None


@dataclass(frozen=True, slots=True)
class SessionView:
    schema: str
    run_id: int
    session_id: str
    claim_key: ClaimKey
    candidate_id: int
    route: EligibilityRoute
    lane: PriorityLane
    created_at: float
    deadline: float
    state: SessionState
    method: Method
    configuration_version: str
    passive_roots: tuple[CaptureKey, ...]
    active_roots: tuple[CaptureKey, ...]
    queries: tuple[QueryView, ...]
    outstanding: tuple[str, ...]
    last_assessed_at: float | None
    reasons: tuple[str, ...]
    assessment_disposition: str | None = None
