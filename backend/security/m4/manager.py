"""Bounded Stage 3 consumer and passive-first session lifecycle."""
from collections import Counter, deque
from dataclasses import dataclass, field, replace

from backend.security.verification.models import EligibilityRoute, PriorityLane

from .assessment import MAX_OBSERVATIONS, Assessment, BehavioralTrust, Disposition, LineageLink, Method
from .claims import COLLISION, Claim, ClaimKey
from .observation_store import EvidenceMatches
from .observations import CaptureKey, EvidenceScope
from .outcomes import (OUTCOME_SCHEMA, SNAPSHOT_SCHEMA, HandoffDisposition, VerificationOutcome,
                       VerificationSnapshot)
from .sessions import SESSION_SCHEMA, WINDOW_SECONDS, QueryView, SessionState, SessionView
from .transport import QUERY_SCHEMA, WitnessQuery, encode_wire

_EPSILON = 1e-8
_STARTED_LIMIT = 512  # Stage 4B admits at most 512 distinct claim keys per run.
_HANDOFF_LIMIT = 256
_DEFINITIVE = (Disposition.CORROBORATED, Disposition.CONTRADICTED)
_REPLIED = ("observations", "unknown", "refused")


@dataclass(slots=True)
class _Session:
    session_id: str
    claim: Claim
    candidate_id: int
    route: EligibilityRoute
    lane: PriorityLane
    created_at: float
    deadline: float
    deadline_reason: str
    scope: EvidenceScope
    state: SessionState = SessionState.CREATED
    queries: dict[str, QueryView] = field(default_factory=dict)
    outstanding: set[str] = field(default_factory=set)
    active_roots: dict[CaptureKey, None] = field(default_factory=dict)
    passive_roots: tuple[CaptureKey, ...] = ()
    assessment: Assessment | None = None
    matches: EvidenceMatches | None = None
    evidence_revision: int = -1
    active_started: bool = False
    reasons: dict[str, None] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AssessmentWork:
    session_id: str
    state: SessionState
    claim: Claim
    matches: EvidenceMatches
    trust: tuple[BehavioralTrust, ...]
    lineage: tuple[LineageLink, ...]


@dataclass(frozen=True, slots=True)
class WorkBatch:
    now: float
    tick: int
    epoch: int
    revision: int
    jobs: tuple[AssessmentWork, ...]


class LiveVerification:
    """The engine serializes state access and evaluates immutable jobs outside its lock."""

    def __init__(self, settings, run_id):
        self.settings = settings
        self.run_id = run_id
        self.epoch = 0
        self.busy = False
        self._last_tick = -1
        self._started = set()
        self._seen_handoffs = {}
        self._sessions = {}
        self._queries = {}
        self._lineage = {}
        self._charges = deque()
        self._handoffs = deque(maxlen=settings.recent_handoffs)
        self._outcomes = deque(maxlen=settings.recent_outcomes)
        self._counts = Counter()

    def interrupt(self):
        self.epoch += 1

    def critical_admission(self, outcome):
        self._counts[f"critical_admission.{outcome}"] += 1

    def annotate_lineage(self, link, io):
        if type(link) is not LineageLink or link.root.run_id != self.run_id or io.observation(link.root) is None:
            return "unknown_root"
        key = link.root, link.kind
        if key in self._lineage:
            return "duplicate" if self._lineage[key] == link else "lineage_conflict"
        if len(self._lineage) >= 2 * MAX_OBSERVATIONS:
            return "lineage_capacity"
        self._lineage[key] = link
        self.interrupt()
        for session in self._sessions.values():
            if session.assessment is not None:
                session.state = SessionState.REASSESSMENT
        return "accepted"

    def _window_usage(self, now):
        live = [(queries, offered, accepted) for at, queries, offered, accepted in self._charges
                if at > now - WINDOW_SECONDS]
        return tuple(sum(row[i] for row in live) for i in range(3))

    def snapshot(self, now):
        return VerificationSnapshot(SNAPSHOT_SCHEMA, self.run_id, now, self.settings,
                                    len(self._sessions), sum(len(session.outstanding) for session in self._sessions.values()),
                                    tuple(self._view(session) for session in self._sessions.values()),
                                    tuple(self._handoffs), tuple(self._outcomes), tuple(sorted(self._counts.items())),
                                    *self._window_usage(now))

    def session_assessment(self, session_id):
        session = self._sessions.get(session_id)
        return session.assessment if session is not None else None

    def recent_outcomes(self):
        return tuple(self._outcomes)

    def _view(self, session):
        return SessionView(SESSION_SCHEMA, self.run_id, session.session_id, session.claim.key,
                           session.candidate_id, session.route, session.lane, session.created_at,
                           session.deadline, session.state, self.settings.method, self.settings.version,
                           session.passive_roots, tuple(session.active_roots), tuple(session.queries.values()),
                           tuple(qid for qid in session.queries if qid in session.outstanding),
                           session.assessment.evaluated_at if session.assessment else None, tuple(session.reasons),
                           session.assessment.disposition.value if session.assessment else None)

    def _handoff(self, candidate, now, disposition, claim_key=None, session_id=None):
        self._counts[f"handoff.{disposition}"] += 1
        if disposition.endswith("CAPACITY") or disposition in ("CLAIMANT_BUSY", "SCOPE_BUSY"):
            self._counts["capacity_rejections"] += 1
        self._handoffs.append(HandoffDisposition(candidate.candidate_id, candidate.run_id, candidate.vehicle_id,
                                                candidate.presence_episode, candidate.route, candidate.lane, now,
                                                disposition, claim_key, session_id))

    def _resolve_claim(self, candidate, io):
        if candidate.claim_id is not None:
            key = ClaimKey(candidate.run_id, candidate.vehicle_id, candidate.presence_episode, candidate.claim_id)
            return io.claim(key)
        choices = (claim for claim in io.claims(candidate.vehicle_id, candidate.presence_episode)
                   if claim.key not in self._started and self._is_factual(claim))
        return min(choices, key=lambda claim: (-claim.content.observed_at, claim.key.claim_id), default=None)

    @staticmethod
    def _is_factual(claim):
        return (claim is not None and claim.content.predicate == COLLISION and claim.content.values.subject_id is None)

    def accept_handoff(self, candidate, io):
        now = io.now
        if candidate.run_id != self.run_id or io.episode(candidate.vehicle_id) != candidate.presence_episode:
            self._handoff(candidate, now, "STALE_HANDOFF")
            return
        if now >= candidate.expires_at:
            self._handoff(candidate, now, "HANDOFF_EXPIRED")
            return
        if candidate.candidate_id in self._seen_handoffs:
            self._handoff(candidate, now, "DUPLICATE_HANDOFF")
            return
        if len(self._seen_handoffs) >= _HANDOFF_LIMIT or len(self._started) >= _STARTED_LIMIT:
            self._handoff(candidate, now, "IDENTITY_CAPACITY")
            return
        self._seen_handoffs[candidate.candidate_id] = candidate.expires_at
        claim = self._resolve_claim(candidate, io)
        if not self._is_factual(claim):
            self._handoff(candidate, now, "NO_ELIGIBLE_CLAIM")
            return
        key = claim.key
        if candidate.route is EligibilityRoute.CRITICAL_CLAIM and not io.authorized(key, candidate):
            self._handoff(candidate, now, "CRITICAL_AUTHORIZATION_UNAVAILABLE", key)
            return
        scope = EvidenceScope.from_claim(claim)
        for rejected, reason in (
            (key in self._started, "CLAIM_ALREADY_STARTED"),
            (len(self._sessions) >= self.settings.sessions, "SESSION_CAPACITY"),
            (any(s.claim.key.source_id == key.source_id for s in self._sessions.values()), "CLAIMANT_BUSY"),
            (any(s.scope == scope for s in self._sessions.values()), "SCOPE_BUSY"),
        ):
            if rejected:
                self._handoff(candidate, now, reason, key)
                return
        deadline, reason = min((
            (claim.content.expires_at, "CLAIM_DEADLINE"),
            (candidate.expires_at, "CANDIDATE_DEADLINE"),
            (now + self.settings.max_duration, "SESSION_DURATION_LIMIT"),
        ), key=lambda item: item[0])
        sid = f"live-{candidate.candidate_id}"
        self._sessions[sid] = _Session(sid, claim, candidate.candidate_id, candidate.route, candidate.lane,
                                       now, deadline, reason, scope)
        self._started.add(key)
        self._counts["sessions_started"] += 1
        self._handoff(candidate, now, "STARTED", key, sid)

    def _finish(self, session, io, state, disposition, reason):
        for qid in tuple(session.outstanding):
            io.close_query(qid)
            entry = session.queries[qid]
            session.queries[qid] = replace(entry, reply=entry.reply or "cancelled")
        for qid in session.queries:
            self._queries.pop(qid, None)
        session.outstanding.clear()
        session.state = state
        session.reasons[reason] = None
        self._counts[f"outcome.{disposition}"] += 1
        self._counts[f"terminal.{state.value}"] += 1
        if state is SessionState.COMPLETED and not session.active_started:
            self._counts["passive_only_completions"] += 1
        reasons = tuple(dict.fromkeys((*session.reasons, *(session.assessment.reasons if session.assessment else ()))))
        self._outcomes.append(VerificationOutcome(OUTCOME_SCHEMA, self._view(session), io.now,
                                                   disposition, session.assessment, reasons))
        del self._sessions[session.session_id]

    def _finish_inconclusive(self, session, io, reason):
        decision = session.assessment.disposition if session.assessment else Disposition.INSUFFICIENT
        if decision in _DEFINITIVE or decision in (Disposition.NON_ASSESSABLE, Disposition.DIAGNOSTIC_ONLY):
            decision = Disposition.INSUFFICIENT
        self._finish(session, io, SessionState.COMPLETED, decision.value, reason)

    def _session_current(self, session, io):
        key = session.claim.key
        current = io.claim(key)
        return (io.episode(key.source_id) == key.episode and current is not None
                and current.content_digest == session.claim.content_digest)

    def _refresh(self, session, io):
        # Observe transport closures before deciding a deadline outcome.
        for qid in tuple(qid for qid in session.queries if qid in session.outstanding):
            state = io.query_state(qid)
            if state != "outstanding":
                if state == "expired":
                    self._counts["query_timeouts"] += 1
                elif state == "unavailable":
                    self._counts["witness_unavailable"] += 1
                entry = session.queries[qid]
                session.queries[qid] = replace(entry, reply=state or "unavailable")
                session.outstanding.remove(qid)
                session.state = SessionState.REASSESSMENT
        key = session.claim.key
        if io.now >= session.claim.content.expires_at:
            self._finish(session, io, SessionState.EXPIRED, "EXPIRED", "CLAIM_EXPIRED")
        elif io.episode(key.source_id) != key.episode:
            self._finish(session, io, SessionState.CANCELLED, "CANCELLED", "CLAIMANT_EPISODE_ENDED")
        elif not self._session_current(session, io):
            self._finish(session, io, SessionState.CANCELLED, "CANCELLED", "CLAIM_SUPERSEDED_OR_REMOVED")
        elif io.now >= session.deadline:
            self._finish_inconclusive(session, io, session.deadline_reason)

    def _defer(self, session, reason):
        self._counts["budget_deferrals"] += 1
        session.reasons[reason] = None

    def _offer_query(self, session, io):
        if session.outstanding:
            return
        if len(session.queries) >= self.settings.queries_per_session:
            self._finish_inconclusive(session, io, "SESSION_QUERY_LIMIT")
            return
        deadline = min(session.deadline, io.now + self.settings.query_timeout)
        if deadline - io.now + _EPSILON < self.settings.minimum_active_window:
            self._finish_inconclusive(session, io, "ACTIVE_WINDOW_TOO_SHORT")
            return
        if io.now < session.scope.end:
            return  # The requested observation interval has not ended yet.
        attempted = {query.witness_id for query in session.queries.values()}
        witness = next((w for w in io.witnesses(session.claim.key) if w.rsu and w.source_id not in attempted), None)
        if witness is None:
            self._finish_inconclusive(session, io, "NO_ADDITIONAL_WITNESS")
            return
        qid = f"{session.session_id}-q{len(session.queries) + 1}"
        query = WitnessQuery(QUERY_SCHEMA, self.run_id, qid, session.session_id, witness.source_id, witness.episode,
                             session.scope, ("captures",), deadline)
        wire = encode_wire(query)
        offers, offered_bytes, _ = self._window_usage(io.now)
        if offers >= self.settings.queries_per_window or offered_bytes + len(wire) > self.settings.offer_bytes_per_window:
            self._defer(session, "QUERY_WINDOW_BUDGET")
            return
        if not io.has_query_capacity():
            self._defer(session, "COLLECTOR_QUERY_CAPACITY")
            return
        status = io.send_query(witness.rsu, session.claim.key, wire).status
        if status not in ("delivered", "not_delivered"):
            self._defer(session, "COLLECTOR_OFFER_DEFERRED")
            return
        if not session.active_started:
            session.active_started = True
            self._counts["active_collection_sessions"] += 1
        self._charges.append((io.now, 1, len(wire), 0))
        self._counts["query_offers"] += 1
        self._counts["query_offered_bytes"] += len(wire)
        session.queries[qid] = QueryView(qid, witness.source_id, witness.episode, io.now, deadline, len(wire), status)
        if status == "delivered":
            session.outstanding.add(qid)
            self._queries[qid] = session
            session.state = SessionState.AWAITING_RESPONSES
            self._counts["queries_delivered"] += 1
        else:
            self._counts["queries_not_delivered"] += 1

    def manages_reply(self, query_id):
        return query_id in self._queries

    def check_reply_offer(self, reply, source, episode, size, io):
        session = self._queries[reply.query_id]
        entry = session.queries[reply.query_id]
        now = io.now
        if now >= session.deadline or not self._session_current(session, io):
            return "query_unavailable"
        if reply.query_id not in session.outstanding or entry.reply is not None:
            return "duplicate_reply"
        if ((source, episode) != (entry.witness_id, entry.episode) or reply.run_id != self.run_id
                or (reply.responder_id, reply.episode) != (source, episode)
                or not entry.offered_at <= reply.responded_at <= now < entry.deadline):
            return "reply_binding_mismatch"
        _, offered, accepted = self._window_usage(now)
        if (offered + size > self.settings.offer_bytes_per_window
                or accepted + size > self.settings.accepted_reply_bytes_per_window):
            self._defer(session, "REPLY_WINDOW_BUDGET")
            return "m4_byte_budget"
        return None

    def record_reply(self, reply, size, result, now):
        if result.status not in (*_REPLIED, "not_delivered", "capture_binding_mismatch", "invalid_payload"):
            return
        session = self._queries[reply.query_id]
        entry = session.queries[reply.query_id]
        delivered = result.status in _REPLIED
        self._charges.append((now, 0, size, size if delivered else 0))
        self._counts["reply_offers"] += 1
        self._counts["reply_offered_bytes"] += size
        session.queries[reply.query_id] = replace(entry, reply_bytes=size, reply=result.status,
                                                  observation_statuses=result.observations,
                                                  reply_delivery=result.status)
        if delivered:
            self._counts["replies_delivered"] += 1
            self._counts["accepted_reply_bytes"] += size
            self._counts[f"reply.{result.status}"] += 1
            for capture, disposition in zip(reply.observations, result.observations):
                if disposition == "accepted":
                    session.active_roots[capture.key] = None
            session.outstanding.discard(reply.query_id)
            session.state = SessionState.REASSESSMENT
        else:
            self._counts[f"reply.{result.status}"] += 1

    def _offer_replies(self, session, io):
        for entry in tuple(session.queries.values()):
            if (entry.query_id in session.outstanding and entry.reply is None
                    and io.now - entry.offered_at + _EPSILON >= self.settings.reply_delay):
                io.offer_reply(entry.witness_id, entry.query_id)

    def prepare(self, io):
        if self.busy or self._last_tick == io.tick:
            return None
        self._last_tick = io.tick
        while self._charges and self._charges[0][0] <= io.now - WINDOW_SECONDS:
            self._charges.popleft()
        for key, expiry in tuple(self._seen_handoffs.items()):
            if io.now >= expiry:
                del self._seen_handoffs[key]
        for key in tuple(self._lineage):
            if io.observation(key[0]) is None:
                del self._lineage[key]
        for session in tuple(self._sessions.values()):
            self._refresh(session, io)
        free = self.settings.sessions - len(self._sessions)
        if io.scheduler_pending():
            if free:
                for candidate in io.pull(free):
                    self.accept_handoff(candidate, io)
            else:
                self._counts["session_capacity_deferrals"] += 1
        jobs = []
        for session in tuple(self._sessions.values()):
            self._offer_replies(session, io)
        revision = io.revision
        for session in tuple(self._sessions.values()):
            if len(jobs) >= self.settings.assessments_per_tick:
                break
            matches = None
            if session.evidence_revision != revision:
                matches = io.evidence(session.claim.key)
                if session.assessment is not None and matches != session.matches:
                    session.state = SessionState.REASSESSMENT
                session.evidence_revision = revision
            if session.state in (SessionState.CREATED, SessionState.PASSIVE_EVALUATION, SessionState.REASSESSMENT):
                if session.state is SessionState.CREATED:
                    session.state = SessionState.PASSIVE_EVALUATION
                matches = matches if matches is not None else io.evidence(session.claim.key)
                if matches is not None:
                    trust = io.trust(matches) if self.settings.method is Method.REPUTATION else ()
                    jobs.append(AssessmentWork(session.session_id, session.state, session.claim, matches, trust,
                                               tuple(self._lineage.values())))
            elif session.state is SessionState.ACTIVE_COLLECTION:
                self._offer_query(session, io)
        if jobs:
            self.busy = True
            return WorkBatch(io.now, io.tick, self.epoch, revision, tuple(jobs))
        return None

    def commit(self, batch, results, io):
        if (io.now, io.tick, self.epoch, io.revision) != (batch.now, batch.tick, batch.epoch, batch.revision):
            self.discard(batch)
            return
        active = []
        for job, result in zip(batch.jobs, results):
            session = self._sessions.get(job.session_id)
            if (session is None or session.state is not job.state or not self._session_current(session, io)
                    or io.now >= session.deadline
                    or (self.settings.method is Method.REPUTATION and job.trust != io.trust(job.matches))):
                self._counts["stale_assessments"] += 1
                continue
            self._counts["assessments"] += 1
            self._counts[f"assessment.{job.state.value}"] += 1
            session.assessment = result
            session.matches = job.matches
            session.passive_roots = tuple(dict.fromkeys(use.observation.capture.key for use in result.evidence
                                            if use.observation is not None
                                            and use.observation.capture.key not in session.active_roots))
            if result.disposition in _DEFINITIVE:
                self._finish(session, io, SessionState.COMPLETED, result.disposition.value, "ASSESSMENT_SUFFICIENT")
            elif result.disposition is Disposition.NON_ASSESSABLE:
                self._finish_inconclusive(session, io, "ASSESSMENT_NON_ASSESSABLE")
            elif session.outstanding:
                session.state = SessionState.AWAITING_RESPONSES
            else:
                session.state = SessionState.ACTIVE_COLLECTION
                active.append(session)
        for session in active:
            self._offer_query(session, io)

    def discard(self, batch):
        self._counts["stale_assessments"] += len(batch.jobs)
