"""Opt-in controller coordination for modeled RSU handovers."""

from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass, field
from time import perf_counter_ns
from typing import TYPE_CHECKING

from backend.core.rsu_intelligence import SERVING_TTL, open_rsu_publisher, serving_values
from backend.network.vehicle import AssociationChange
from backend.security.intelligence import IntelligenceKey, IntelligencePublisher, RSUIntelligenceCache, Summary
from backend.security.m1_static.rules import packet_for

if TYPE_CHECKING:
    from backend.security.intelligence_transport import LoopbackPublisher


@dataclass(frozen=True, slots=True)
class Ownership:
    subject: str
    generation: int
    epoch: int
    rsu: str | None
    incarnation: object = field(repr=False)


@dataclass(frozen=True, slots=True)
class Handover:
    ownership: Ownership
    association: AssociationChange
    sync_started_ns: int


@dataclass(frozen=True, slots=True)
class Completion:
    handover: Handover
    intelligence_ns: int
    policy_ready_ns: int
    completed_ns: int
    policy: tuple[tuple[str, str, str | None], ...]  # traffic, action, deciding rule
    application_bytes: int = 0
    frame_bytes: int = 0


@dataclass(slots=True)
class _Attempt:
    handover: Handover
    reader: object
    publisher: IntelligencePublisher
    keys: tuple[IntelligenceKey, ...]
    serving: Summary | None = None
    cache: RSUIntelligenceCache | None = None
    future: Future | None = None
    link: LoopbackPublisher | None = None
    expected_rows: int = 0
    available_ns: int | None = None
    failure: str | None = None
    completion: Completion | None = None


class HandoverController:
    """Trusted controller adapter. Tickets and RSU grants convey no action rights.

    The engine keeps enforcing installed policy under its existing lock. Its
    run and association epoch fence all previous owners before publication.
    Only explicitly requested, subject-scoped summaries leave the controller.
    """

    def __init__(self, engine):
        self._engine = engine
        self._generation = engine.traffic_generation
        self._attempts = {}
        with engine.lock:
            if not hasattr(engine, "_ownership_incarnation"):
                engine._ownership_incarnation = object()
            self._incarnation = engine._ownership_incarnation

    def _ownership(self, subject):
        if type(subject) is not str:
            return None
        vehicle = self._engine.vehicles.get(subject)
        if vehicle is None:
            return None
        return Ownership(subject, self._engine.traffic_generation, vehicle.association_epoch,
                         vehicle.rsu if vehicle.mobility_active else None, self._incarnation)

    def ownership(self, subject):
        with self._engine.lock:
            return self._ownership(subject)

    def is_current(self, ownership):
        """Check the current controller scope. This is not an enforcement API."""
        with self._engine.lock:
            return (type(ownership) is Ownership and ownership.rsu is not None
                    and self._ownership(ownership.subject) == ownership)

    def begin(self, expected, reader, *, extras=(), retry=None):
        """Open one bounded synchronization attempt for an observed scope.

        Duplicates from the same reader/scope reuse the ticket. Recovery requires
        the exact old ticket and opens a new stream; it never changes ownership.
        """
        if (type(extras) is not tuple or len(extras) > 3
                or any(kind not in ("traffic", "m4", "candidate") for kind in extras)
                or len(set(extras)) != len(extras)):
            raise ValueError("Invalid optional handover intelligence keys")
        engine = self._engine
        with engine.lock:
            if self._generation != engine.traffic_generation:
                for attempt in self._attempts.values():
                    attempt.publisher.close()
                self._attempts.clear()
                self._generation = engine.traffic_generation
            if not self.is_current(expected):
                return None
            previous = self._attempts.get(expected.subject)
            keys = tuple(IntelligenceKey(expected.subject, kind) for kind in ("serving", *extras))
            if previous and previous.handover.ownership == expected:
                if previous.reader is not reader or previous.keys != keys:
                    return None
                if retry is None:
                    return previous.handover
                if retry is not previous.handover or previous.completion is not None:
                    return None
            elif retry is not None:
                return None
            association = engine.vehicles[expected.subject].association_change
            handover = Handover(expected, association, perf_counter_ns())
            publisher = open_rsu_publisher(engine, expected.rsu, reader, keys, expires_at=engine.t + SERVING_TTL)
            if previous:
                previous.publisher.close()
            self._attempts[expected.subject] = _Attempt(handover, reader, publisher, keys)
            return handover

    def _current(self, handover):
        if type(handover) is not Handover or not self.is_current(handover.ownership):
            return None
        ownership = handover.ownership
        attempt = self._attempts.get(ownership.subject)
        if attempt and attempt.handover is handover:
            return attempt
        return None

    def grant(self, handover):
        """Return the current reader grant for optional 7E transport setup."""
        with self._engine.lock:
            attempt = self._current(handover)
            if attempt and self._engine.t < attempt.publisher.grant.expires_at:
                return attempt.publisher.grant

    def _prepare(self, attempt):
        for key in attempt.keys:
            attempt.publisher.refresh(key)
        message = attempt.publisher.snapshot(attempt.reader)
        if message is not None:
            attempt.serving = dict(message.records).get(attempt.keys[0])
        if attempt.serving is None:
            attempt.failure = "MISSING_INTELLIGENCE"
        return message

    def deliver_local(self, handover):
        """Admit one snapshot into the scoped in-process cache and return it."""
        with self._engine.lock:
            attempt = self._current(handover)
            if attempt is None or attempt.serving is not None or attempt.failure:
                return None
            message = self._prepare(attempt)
            if attempt.failure:
                return None
            cache = RSUIntelligenceCache(attempt.publisher, attempt.reader)
            if (cache.admit(attempt.publisher, message) != "APPLIED"
                    or cache.read(attempt.reader, attempt.keys[0], classification="serving") != attempt.serving):
                attempt.failure = "ADMISSION_FAILED"
                return None
            attempt.available_ns = perf_counter_ns()
            attempt.cache = cache
            return cache

    def offer(self, handover, link):
        """Submit a scoped snapshot to an optional authenticated 7E worker."""
        from backend.security.intelligence_transport import LoopbackPublisher

        with self._engine.lock:
            attempt = self._current(handover)
            if attempt is None or attempt.serving is not None or attempt.failure:
                return False
            if not isinstance(link, LoopbackPublisher) or link.grant != attempt.publisher.grant:
                return False
            started = perf_counter_ns()
            message = self._prepare(attempt)
            if attempt.failure:
                return False
            prepared = perf_counter_ns()
            attempt.expected_rows = len(message.records)
            attempt.link = link
            attempt.future = link.submit(message, logical_now=message.issued_at, ready_ns=handover.sync_started_ns,
                                         prepared_ns=prepared, prepare_started_ns=started)
            if attempt.future is None:
                attempt.failure = "TRANSPORT_UNAVAILABLE"
                attempt.link = None
                return False
            return True

    def poll(self, handover):
        """Read readiness without waiting; completion concerns modeled policy only."""
        engine = self._engine
        with engine.lock:
            attempt = self._current(handover)
            if attempt is None:
                return "STALE_OWNERSHIP"
            if attempt.completion is not None:
                return attempt.completion
            if attempt.failure:
                return attempt.failure
            if attempt.serving is None:
                return "WAITING_FOR_INTELLIGENCE"
            if engine.t >= attempt.serving.expires_at:
                return "EXPIRED_INTELLIGENCE"
            receipt = None
            if attempt.future is not None:
                if not attempt.link.connected:
                    return "TRANSPORT_UNAVAILABLE"
                if not attempt.future.done():
                    return "WAITING_FOR_INTELLIGENCE"
                if attempt.future.exception() is not None:
                    return "TRANSPORT_UNAVAILABLE"
                receipt = attempt.future.result()
                if (receipt.get("status") != "APPLIED" or receipt.get("present") != attempt.expected_rows
                        or receipt.get("available") is None or receipt.get("readable_until") is None):
                    return "ADMISSION_FAILED"
                attempt.available_ns = receipt["available"]
            elif attempt.cache.read(attempt.reader, attempt.keys[0], classification="serving") is None:
                return "MISSING_INTELLIGENCE"
            owner = handover.ownership
            if serving_values(engine, owner.subject, owner.rsu, engine.t) != attempt.serving.values:
                attempt.failure = "INTELLIGENCE_CHANGED"
                return attempt.failure
            policy = modeled_policy(engine, owner)
            ready = perf_counter_ns()
            if receipt is not None and ready >= receipt["readable_until"]:
                return "EXPIRED_INTELLIGENCE"
            attempt.completion = Completion(handover, attempt.available_ns, ready, perf_counter_ns(), policy,
                                            receipt["application_bytes"] if receipt else 0,
                                            receipt["frame_bytes"] if receipt else 0)
            attempt.future = attempt.link = None
            attempt.cache = None
            return attempt.completion


def modeled_policy(engine, owner):
    """Project current installed policy for a checked scope under the engine lock."""
    probes = []
    for traffic in ("TELEMETRY", "UDP_FLOOD", "SAFETY"):
        plan = engine._policy_plan(packet_for(owner.subject, engine.victim, traffic, 100, owner.rsu))
        probes.append((traffic, plan["action"], plan["deciding_rule"]))
    return tuple(probes)
