"""Bounded simulation-time eligibility, queueing and dispatch."""
from collections import Counter, deque
from dataclasses import dataclass, field
from random import Random

from backend.security.doubt.models import DOUBT_SCHEMA, DoubtResult
from backend.security.m2_traffic.preprocessing import TIME_EPSILON

from .models import (
    CANDIDATE_SCHEMA, SNAPSHOT_SCHEMA, CandidateKind, ClaimImportance, ClaimObservation,
    EligibilityRoute, EvidenceReference, PriorityLane, SchedulerDecision, SchedulerSnapshot,
    VerificationCandidate, VerificationSettings,
)


LANES = {
    EligibilityRoute.CRITICAL_CLAIM: PriorityLane.CRITICAL,
    EligibilityRoute.ELEVATED_DOUBT: PriorityLane.BEHAVIORAL,
    EligibilityRoute.LOW_DOUBT_AUDIT: PriorityLane.AUDIT,
}
LANE_RANK = {lane: rank for rank, lane in enumerate(PriorityLane)}
FAMILIES = ("m2", "m3")
DECISION_LIMIT = 32


def _priority(candidate):
    return LANE_RANK[candidate.lane], candidate.candidate_id


def _interval(now, width):
    return int((now + TIME_EPSILON) / width)


@dataclass(slots=True)
class _Persistence:
    last: EvidenceReference | None = None
    count: int = 0
    issued_through: float = -1.0

    def record(self, reference, limit):
        previous = self.last
        if previous is not None:
            if reference.sequence_time <= previous.sequence_time + TIME_EPSILON:
                return
            if reference.family == "m2" and reference.observed_from < previous.observed_at - TIME_EPSILON:
                return
            if reference.observed_at > previous.expires_at + TIME_EPSILON:
                self.count = 0
        self.last = reference
        self.count = min(limit, self.count + 1)


@dataclass(slots=True)
class _Episode:
    identity: int
    persistence: dict[str, _Persistence] = field(
        default_factory=lambda: {family: _Persistence() for family in FAMILIES})
    claims: dict[str, float] = field(default_factory=dict)
    audit_interval: int = -1


class VerificationScheduler:
    """The engine serializes mutations and supplies current Stage 3B results."""

    def __init__(self, settings: VerificationSettings, *, seed: int, physical_max_age: float):
        self.settings = settings
        self._seed = (settings.audit_seed if settings.audit_seed is not None
                      else f"marsnet-verification-audit:{seed}")
        self._physical_max_age = physical_max_age
        self._rng = Random(self._seed)
        self.begin_run(0)

    def begin_run(self, run_id: int):
        self.run_id = run_id
        self._rng.seed(self._seed)
        self._episodes: dict[str, _Episode] = {}
        self._pending: dict[tuple, VerificationCandidate] = {}
        self._totals: Counter = Counter()
        self._recent: deque[SchedulerDecision] = deque(maxlen=DECISION_LIMIT)
        self._next_id = 1
        self._budget_index = -1
        self._dispatches: Counter = Counter()
        self._dispatched = 0
        self._audits = 0
        self._deferred: set[int] = set()

    def _current(self, now, results):
        return {result.vehicle_id: result for result in results
                if result.schema == DOUBT_SCHEMA and result.run_id == self.run_id
                and abs(now - result.evaluated_at) <= TIME_EPSILON}

    def _signals(self, now, result):
        """Reference evidence already declared usable by Stage 3B."""
        volume, physical = (), []
        sample = result.traffic_evidence
        if result.m2.usable and sample is not None and now < sample.window_end + sample.window_seconds:
            ref = EvidenceReference("m2", sample.evidence_id, sample.window_start,
                                    sample.window_end, sample.window_end + sample.window_seconds)
            volume = ((result.m2.score, ref),)
        if result.m3.usable:
            for item in result.physical_observations:
                if item.report_time is None or item.severity is None:
                    continue
                expiry = min(item.report_time, item.received_at) + self._physical_max_age
                if now >= expiry:
                    continue
                start = (item.anchor_time if item.anchor_time is not None
                         and item.kind != "ABSOLUTE_PHYSICAL_VIOLATION" else item.received_at)
                ref = EvidenceReference("m3", f"{item.report_time}/{item.received_at}",
                                        min(start, item.received_at), item.received_at, expiry, item.report_time)
                physical.append((item.severity, ref))
        return {"m2": volume, "m3": tuple(physical)}

    def _decision(self, now, outcome, reason, vehicle, route, candidate_id=None):
        decision = SchedulerDecision(now, outcome, reason, vehicle, route, candidate_id)
        self._totals[outcome] += 1
        self._recent.append(decision)
        return decision

    def _remove(self, candidate):
        del self._pending[candidate.dedup_key]
        self._deferred.discard(candidate.candidate_id)

    def _invalid_reason(self, candidate, now, current, signals):
        if now >= candidate.expires_at:
            return "CANDIDATE_EXPIRED"
        result = current.get(candidate.vehicle_id)
        if result is None or result.presence_episode != candidate.presence_episode:
            return "PRESENCE_ENDED"
        if candidate.claim_scope is not None:
            return None if candidate.claim_scope.applies(result.rsu, result.region) else "CLAIM_SCOPE_CHANGED"
        if candidate.route == EligibilityRoute.LOW_DOUBT_AUDIT and not self._known_low(result):
            return "NO_LONGER_KNOWN_LOW"
        source = signals[candidate.vehicle_id]
        if any(ref not in (available for _, available in source[ref.family]) for ref in candidate.evidence_refs):
            return "EVIDENCE_SUPERSEDED"
        return None

    def _reconcile(self, now, current, signals):
        for vehicle in self._episodes.keys() - current.keys():
            del self._episodes[vehicle]
        for vehicle, result in current.items():
            episode = self._episodes.get(vehicle)
            if episode is None or episode.identity != result.presence_episode:
                self._episodes[vehicle] = _Episode(result.presence_episode)
            elif episode.claims:
                for claim_id, expires in tuple(episode.claims.items()):
                    if now >= expires:
                        del episode.claims[claim_id]
        for candidate in tuple(self._pending.values()):
            reason = self._invalid_reason(candidate, now, current, signals)
            if reason is not None:
                self._remove(candidate)
                self._decision(now, "expired" if reason == "CANDIDATE_EXPIRED" else "invalidated",
                               reason, candidate.vehicle_id, candidate.route, candidate.candidate_id)

    def _state(self, now, results):
        current = self._current(now, results)
        return current, {vehicle: self._signals(now, result) for vehicle, result in current.items()}

    def reconcile(self, now, results: tuple[DoubtResult, ...]):
        self._reconcile(now, *self._state(now, results))

    def _admit(self, now, result, route, refs, reason, *, basis, basis_score=None, claim=None,
               audit_interval_index=None):
        vehicle = result.vehicle_id
        claim_id = claim.claim_id if claim else None
        key = (self.run_id, vehicle, result.presence_episode, route, claim_id)
        if key in self._pending:
            return self._decision(now, "duplicate", "CANDIDATE_ALREADY_PENDING", vehicle, route)
        lane = LANES[route]
        own = [candidate for candidate in self._pending.values() if candidate.vehicle_id == vehicle]
        overflow = (own if len(own) >= self.settings.pending_per_vehicle else
                    self._pending.values() if len(self._pending) >= self.settings.pending_capacity else ())
        if overflow:
            victim = max(overflow, key=_priority)
            if LANE_RANK[victim.lane] <= LANE_RANK[lane]:
                code = "VEHICLE_CAPACITY" if overflow is own else "GLOBAL_CAPACITY"
                return self._decision(now, "capacity_rejected", code, vehicle, route)
            self._remove(victim)
            self._decision(now, "preempted", "HIGHER_PRIORITY_ADMITTED",
                           victim.vehicle_id, victim.route, victim.candidate_id)
        candidate_id = self._next_id
        self._next_id += 1
        candidate = VerificationCandidate(
            schema=CANDIDATE_SCHEMA, candidate_id=candidate_id,
            kind=CandidateKind.CLAIM_REQUEST if claim else CandidateKind.VEHICLE_ADVISORY,
            run_id=self.run_id, vehicle_id=vehicle, presence_episode=result.presence_episode,
            claim_id=claim_id, claim_scope=claim.scope if claim else None,
            observed_at=max(ref.observed_at for ref in refs), evaluated_at=result.evaluated_at,
            evidence_refs=refs, behavioral_doubt=result.behavioral_doubt, evidence_gap=result.evidence_gap,
            family_support=tuple(family for family in FAMILIES if getattr(result, family).usable),
            route=route, lane=lane, priority_basis=basis, basis_score=basis_score, dedup_key=key,
            audit_interval_index=audit_interval_index,
            created_at=now, expires_at=min(now + self.settings.candidate_lifetime, *(ref.expires_at for ref in refs)),
            reason_codes=(reason,),
        )
        self._pending[key] = candidate
        return self._decision(now, "admitted", reason, vehicle, route, candidate_id)

    def submit_claim(self, now, claim: ClaimObservation, *, authority: str, results: tuple[DoubtResult, ...]):
        if type(claim) is not ClaimObservation:
            raise TypeError("Expected a typed ClaimObservation")
        route = EligibilityRoute.CRITICAL_CLAIM
        current, signals = self._state(now, results)
        self._reconcile(now, current, signals)
        result = current.get(claim.vehicle_id)
        if authority not in self.settings.claim_authorities:
            reason = "CLAIM_AUTHORITY_UNRECOGNIZED"
        elif claim.importance != ClaimImportance.CRITICAL:
            reason = "CLAIM_NOT_CRITICAL"
        elif (result is None or claim.run_id != self.run_id or claim.presence_episode != result.presence_episode
              or claim.observed_at < result.presence_started_at - TIME_EPSILON):
            reason = "CLAIM_PRESENCE_MISMATCH"
        elif not claim.observed_at <= now < claim.expires_at:
            reason = "CLAIM_TIME_INVALID"
        elif not claim.scope.applies(result.rsu, result.region):
            reason = "CLAIM_SCOPE_CHANGED"
        else:
            history = self._episodes[claim.vehicle_id].claims
            if claim.claim_id in history:
                return self._decision(now, "duplicate", "CLAIM_ALREADY_ADMITTED", claim.vehicle_id, route)
            if len(history) >= self.settings.claim_history_per_vehicle:
                return self._decision(now, "capacity_rejected", "CLAIM_HISTORY_FULL", claim.vehicle_id, route)
            refs = (EvidenceReference("claim", claim.claim_id, claim.observed_at, claim.observed_at, claim.expires_at),)
            decision = self._admit(now, result, route, refs, "AUTHORIZED_CRITICAL_CLAIM",
                                   basis=authority, claim=claim)
            if decision.outcome == "admitted":
                history[claim.claim_id] = claim.expires_at
            return decision
        return self._decision(now, "rejected", reason, claim.vehicle_id, route)

    def _known_low(self, result):
        return (result.m2.usable and result.m3.usable and result.behavioral_doubt is not None
                and result.behavioral_doubt <= self.settings.low_doubt_threshold)

    def _consider_elevated(self, now, result, signals, state):
        route = EligibilityRoute.ELEVATED_DOUBT
        ready = []
        for family in FAMILIES:
            track = state.persistence[family]
            family_score = getattr(result, family).score
            if family_score is None or family_score < self.settings.elevated_threshold:
                track.count = 0
                continue
            high = [(score, ref) for score, ref in signals[family] if score >= self.settings.elevated_threshold]
            if not high:
                track.count = 0
                continue
            for score, ref in high:
                track.record(ref, self.settings.elevated_observations)
            score, ref = high[-1]
            if (track.count >= self.settings.elevated_observations and ref == track.last
                    and ref.sequence_time > track.issued_through):
                ready.append((score, ref))
        key = (self.run_id, result.vehicle_id, result.presence_episode, route, None)
        if ready and key not in self._pending:
            score, ref = max(ready, key=lambda pair: pair[0])
            decision = self._admit(now, result, route, (ref,), "PERSISTENT_ELEVATED_DOUBT",
                                   basis=ref.family, basis_score=score)
            if decision.outcome == "admitted":
                # A parallel family from the same evaluation cannot requeue it unchanged.
                for _, item in ready:
                    state.persistence[item.family].issued_through = item.sequence_time

    def _consider_audit(self, now, result, signals, state):
        index = _interval(now, self.settings.audit_interval)
        route = EligibilityRoute.LOW_DOUBT_AUDIT
        key = (self.run_id, result.vehicle_id, result.presence_episode, route, None)
        if (self.settings.audit_budget == 0 or self.settings.audit_probability == 0
                or state.audit_interval == index or key in self._pending
                or not self._known_low(result) or not all(signals.values())):
            return
        state.audit_interval = index
        self._totals["audit_opportunities"] += 1
        if self._rng.random() < self.settings.audit_probability:
            self._totals["audit_selected"] += 1
            refs = tuple(signals[family][-1][1] for family in FAMILIES)
            self._admit(now, result, route, refs, "LOW_DOUBT_AUDIT_SELECTED",
                        basis="simulation_time_audit", basis_score=result.behavioral_doubt,
                        audit_interval_index=index)

    def observe(self, now, results: tuple[DoubtResult, ...]):
        current, signals = self._state(now, results)
        self._reconcile(now, current, signals)
        for vehicle in sorted(current):
            result, state = current[vehicle], self._episodes[vehicle]
            self._consider_elevated(now, result, signals[vehicle], state)
            self._consider_audit(now, result, signals[vehicle], state)

    def dispatch(self, now, results: tuple[DoubtResult, ...], *, limit: int | None = None
                 ) -> tuple[VerificationCandidate, ...]:
        """Pull handoffs in existing priority order, up to the consumer's available capacity."""
        if limit is not None and (type(limit) is not int or limit < 0):
            raise ValueError("Dispatch limit must be a nonnegative integer")
        if limit == 0:
            return ()
        self.reconcile(now, results)
        index = _interval(now, self.settings.budget_interval)
        if index != self._budget_index:
            self._budget_index = index
            self._dispatches.clear()
            self._dispatched = self._audits = 0
            self._deferred.clear()
        selected = []
        for candidate in sorted(self._pending.values(), key=_priority):
            if limit is not None and len(selected) >= limit:
                break
            audit = candidate.route == EligibilityRoute.LOW_DOUBT_AUDIT
            vehicle = candidate.vehicle_id
            reason = None
            if self._dispatched >= self.settings.dispatch_budget:
                reason = "GLOBAL_DISPATCH_BUDGET"
            elif self._dispatches[vehicle] >= self.settings.dispatch_per_vehicle:
                reason = "VEHICLE_DISPATCH_BUDGET"
            elif audit and self._audits >= self.settings.audit_budget:
                reason = "AUDIT_DISPATCH_BUDGET"
            if reason is not None:
                if candidate.candidate_id not in self._deferred:
                    self._deferred.add(candidate.candidate_id)
                    self._decision(now, "budget_deferred", reason, vehicle, candidate.route, candidate.candidate_id)
                continue
            self._remove(candidate)
            self._dispatched += 1
            self._dispatches[vehicle] += 1
            self._audits += audit
            selected.append(candidate)
            self._decision(now, "dispatched", "HANDED_TO_CONSUMER", vehicle, candidate.route, candidate.candidate_id)
        return tuple(selected)

    def snapshot(self, now, results: tuple[DoubtResult, ...]) -> SchedulerSnapshot:
        current, signals = self._state(now, results)
        pending = tuple(candidate for candidate in sorted(self._pending.values(), key=_priority)
                        if self._invalid_reason(candidate, now, current, signals) is None)
        index = _interval(now, self.settings.budget_interval)
        same_interval = index == self._budget_index
        return SchedulerSnapshot(SNAPSHOT_SCHEMA, self.run_id, now, pending, tuple(sorted(self._totals.items())),
                                 tuple(self._recent), index, self._dispatched if same_interval else 0,
                                 self._audits if same_interval else 0)

    def pending_vehicle_ids(self):
        """Only these vehicles need doubt results to inspect the current queue."""
        return tuple(dict.fromkeys(candidate.vehicle_id for candidate in self._pending.values()))

    def pending_claim_ids(self, vehicle_id, episode, now, rsu, region):
        """Current claim-linked queue identities for a selected-vehicle read."""
        return tuple(candidate.claim_id for candidate in self._pending.values()
                     if candidate.vehicle_id == vehicle_id and candidate.presence_episode == episode
                     and candidate.claim_id is not None and candidate.expires_at > now
                     and candidate.claim_scope.applies(rsu, region))

    def vehicle_dispatches(self, vehicle_id, interval_index):
        """Read a vehicle's usage in the snapshot's simulation-time interval."""
        return self._dispatches.get(vehicle_id, 0) if interval_index == self._budget_index else 0
