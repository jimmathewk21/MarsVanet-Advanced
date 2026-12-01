"""Explicit passive/active collection. Receives clocks and endpoint summaries only."""
from collections import Counter
from dataclasses import dataclass, replace
from random import Random

from .messages import decode_wire
from .observation_store import ObservationStore
from .observations import Capture, EvidenceScope, applicability, parse_capture
from .transport import (MAX_OBSERVATION_BYTES, MAX_REPLY_BYTES, MAX_REPLY_CAPTURES, REPLY_SCHEMA,
                        WitnessQuery, WitnessReply, decode_reply, encode_wire)
from .witnesses import HistoricalCoverage, discover_witnesses


@dataclass(frozen=True, slots=True)
class CollectionSettings:
    observations: int = 128
    per_source: int = 16
    observation_bytes: int = 192 * 1024
    root_ids: int = 512
    relay_receipts: int = 4
    history: int = 192
    history_per_source: int = 24
    witnesses: int = 8
    outstanding: int = 16
    query_ids: int = 128
    network_offers_per_tick: int = 8
    captures_per_tick: int = 16

    def __post_init__(self):
        bounds = ((self.observations, 128), (self.per_source, self.observations),
                  (self.observation_bytes, 192 * 1024), (self.root_ids, 512), (self.relay_receipts, 4),
                  (self.history, 192), (self.history_per_source, self.history), (self.witnesses, 12),
                  (self.outstanding, 16), (self.query_ids, 128), (self.network_offers_per_tick, 8),
                  (self.captures_per_tick, 16))
        if any(type(value) is not int or not 1 <= value <= ceiling for value, ceiling in bounds):
            raise ValueError("Invalid experimental collection limit")


@dataclass(frozen=True, slots=True)
class CollectionResult:
    status: str
    observations: tuple[str, ...] = ()
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class PendingQuery:
    query: WitnessQuery
    issued_at: float


class EvidenceCollection:
    def __init__(self, settings, seed, run_id):
        self.settings = settings
        self.run_id = run_id
        self.radio_rng = Random(f"m4-evidence-radio:{seed}")
        self.store = ObservationStore(settings)
        self._history = {}
        self._history_counts = Counter()
        self._queries = {}
        self._outstanding = {}
        self._investigated = set()
        self._tick = -1
        self._usage = Counter()

    def reserve(self, tick, *, capture=False):
        if tick != self._tick:
            self._tick = tick
            self._usage.clear()
        label = "capture" if capture else "packet"
        maximum = self.settings.captures_per_tick if capture else self.settings.network_offers_per_tick
        if self._usage[label] >= maximum:
            return False
        self._usage[label] += 1
        return True

    def prune(self, now, endpoints):
        self.store.prune(now)
        for key, capture in tuple(self._history.items()):
            if now >= capture.expires_at:
                del self._history[key]
                self._history_counts[key.source_id] -= 1
        for query_id, pending in tuple(self._outstanding.items()):
            query = pending.query
            endpoint = endpoints.get(query.witness_id)
            if now >= query.deadline or endpoint is None or endpoint.episode != query.episode:
                self._queries[query_id] = "expired" if now >= query.deadline else "unavailable"
                del self._outstanding[query_id]

    def retain_capture(self, capture, presence, now):
        if type(capture) is not Capture:
            return "invalid_capture"
        try:
            wire = encode_wire(capture)
            capture = parse_capture(decode_wire(wire, MAX_OBSERVATION_BYTES))
        except (TypeError, ValueError, RecursionError):
            return "invalid_capture"
        key = capture.key
        if (key.run_id != self.run_id or presence is None or key.episode != presence[0]
                or not presence[1] - 1e-8 <= capture.coverage.covered_from
                or not capture.available_at <= now < capture.expires_at):
            return "invalid_capture_context"
        prior = self._history.get(key)
        if prior is not None:
            return "duplicate" if prior == capture else "capture_conflict"
        if (len(self._history) >= self.settings.history
                or self._history_counts[key.source_id] >= self.settings.history_per_source):
            return "history_capacity"
        self._history[key] = capture
        self._history_counts[key.source_id] += 1
        return "accepted"

    def discover(self, claim, endpoints, now):
        used = tuple(record.capture.key for record in self.store.find(claim, now).usable)
        views = (HistoricalCoverage(capture.key, capture.sensor_id, capture.coverage)
                 for capture in self._history.values() if capture.expires_at > now)
        return discover_witnesses(claim, views, endpoints, used, self.settings.witnesses)

    def receive_observation(self, wire, receipt, now, *, relay=False):
        try:
            capture = parse_capture(decode_wire(wire, MAX_OBSERVATION_BYTES))
        except (TypeError, ValueError):
            return CollectionResult("invalid_payload")
        key = capture.key
        if key.run_id != self.run_id or not capture.available_at <= now < capture.expires_at:
            return CollectionResult("invalid_capture_context")
        if relay:
            return CollectionResult(self.store.relay(capture, receipt, now))
        if ((key.source_id, key.episode) != (receipt.sender_id, receipt.sender_episode)
                or self._history.get(key) != capture):
            return CollectionResult("capture_binding_mismatch")
        return CollectionResult(self.store.admit(capture, receipt, len(wire)))

    def prepare_query(self, query: WitnessQuery, claim, endpoints, now):
        if query.query_id in self._queries:
            return "duplicate_query"
        if (query.run_id != self.run_id or query.scope != EvidenceScope.from_claim(claim)
                or not query.scope.end <= now < query.deadline <= min(now + 5, claim.content.expires_at)):
            return "invalid_query_context"
        key = (query.investigation_id, query.witness_id, query.episode)
        if key in self._investigated:
            return "duplicate_query"
        if not any(w.source_id == query.witness_id and w.episode == query.episode and w.rsu
                   for w in self.discover(claim, endpoints, now)):
            return "witness_unavailable"
        if len(self._queries) >= self.settings.query_ids or len(self._outstanding) >= self.settings.outstanding:
            return "query_capacity"
        # Reserve before offering, including when modeled delivery fails.
        self._queries[query.query_id] = "not_delivered"
        self._investigated.add(key)
        return "prepared"

    def delivered_query(self, query, now):
        self._queries[query.query_id] = "outstanding"
        self._outstanding[query.query_id] = PendingQuery(query, now)

    def query_state(self, query_id):
        return self._queries.get(query_id)

    def has_query_capacity(self):
        return len(self._queries) < self.settings.query_ids and len(self._outstanding) < self.settings.outstanding

    def close_query(self, query_id):
        if self._outstanding.pop(query_id, None) is not None:
            self._queries[query_id] = "cancelled"

    def build_reply(self, query_id, witness, episode, now):
        pending = self._outstanding.get(query_id)
        if pending is None:
            return None
        query = pending.query
        if not now < query.deadline or (witness, episode) != (query.witness_id, query.episode):
            return None
        reply = WitnessReply(REPLY_SCHEMA, self.run_id, query_id, witness, episode, now,
                             "unknown", "no_applicable_capture", ())
        for capture in self._history.values():
            if ((capture.key.source_id, capture.key.episode) != (witness, episode)
                    or not capture.available_at <= now < capture.expires_at
                    or applicability(capture, query.scope) != "usable"):
                continue
            candidate = replace(reply, status="observations", reason=None, observations=(*reply.observations, capture))
            if len(encode_wire(candidate)) <= MAX_REPLY_BYTES:
                reply = candidate
            if len(reply.observations) == MAX_REPLY_CAPTURES:
                break
        return reply

    def receive_reply(self, wire, receipt, now):
        try:
            reply = decode_reply(wire)
        except (TypeError, ValueError):
            return CollectionResult("invalid_payload")
        if reply.run_id != self.run_id:
            return CollectionResult("wrong_run")
        pending = self._outstanding.get(reply.query_id)
        if pending is None or now >= pending.query.deadline:
            state = self._queries.get(reply.query_id)
            return CollectionResult("duplicate_reply" if state == "replied" else "query_unavailable")
        query = pending.query
        if ((reply.responder_id, reply.episode) != (query.witness_id, query.episode)
                or (reply.responder_id, reply.episode) != (receipt.sender_id, receipt.sender_episode)
                or not pending.issued_at <= reply.responded_at <= now):
            return CollectionResult("reply_binding_mismatch")
        for capture in reply.observations:
            if ((capture.key.run_id, capture.key.source_id, capture.key.episode)
                    != (self.run_id, reply.responder_id, reply.episode)
                    or not capture.available_at <= reply.responded_at <= now < capture.expires_at
                    or self._history.get(capture.key) != capture or applicability(capture, query.scope) != "usable"):
                return CollectionResult("capture_binding_mismatch")
        statuses = tuple(self.store.admit(capture, receipt, len(encode_wire(capture)))
                         for capture in reply.observations)
        del self._outstanding[reply.query_id]
        self._queries[reply.query_id] = "replied"
        return CollectionResult(reply.status, statuses, reply.reason)
