"""Optional single-controller recovery of a fixed, authorized serving scope."""

from collections import deque
from dataclasses import dataclass
from enum import Enum
from time import perf_counter_ns

from backend.core.handover import HandoverController, Ownership, modeled_policy
from backend.core.rsu_intelligence import open_rsu_publisher, serving_values
from backend.security.intelligence import IntelligenceKey, MAX_SUBJECT_RECORDS
from backend.security.intelligence_transport import AuthenticationError, LoopbackPublisher, ProtocolError


class State(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DISCONNECTED = "disconnected"
    RECONCILING = "reconciling"
    RESYNCHRONIZING = "resynchronizing"
    RESTORED = "restored"
    EXHAUSTED = "exhausted"
    REJECTED = "rejected"
    CLOSED = "closed"


_READY = (State.HEALTHY, State.RESTORED)
_TERMINAL = (State.EXHAUSTED, State.REJECTED, State.CLOSED)
_SECURITY_REJECTIONS = ("AUTHENTICATION_FAILED", "PROTOCOL_REJECTED", "INVALID", "UNAUTHORIZED", "STALE_EVIDENCE")


@dataclass(frozen=True, slots=True)
class RecoveryReceipt:
    path: str
    records: int
    detected_ns: int
    attempt_ns: int
    spawned_ns: int | None
    authenticated_ns: int | None
    connected_ns: int | None
    reconciled_ns: int
    frame_authentication_ns: int
    available_ns: int
    ready_ns: int
    application_bytes: int
    frame_bytes: int
    policy: tuple


class RSURecovery:
    """Drive from one optional maintenance caller outside simulator ticks.

    Service and publish can wait on bounded loopback operations. They do not
    hold the engine lock during I/O, startup, cleanup or retry delays. The
    caller schedules the next call at `retry_at_ns`; one call tries at most
    once. A fresh explicit scope is required after revocation or exhaustion.
    """

    def __init__(self, engine, owners, *, max_attempts=3, retry_seconds=.1, io_timeout=1.5, trace=False,
                 worker_group=None):
        if (type(owners) is not tuple or not 1 <= len(owners) <= MAX_SUBJECT_RECORDS
                or any(type(owner) is not Ownership or owner.rsu is None for owner in owners)
                or len({owner.subject for owner in owners}) != len(owners)
                or any(owner.rsu != owners[0].rsu for owner in owners)):
            raise ValueError("Expected one bounded set of distinct serving subjects at one RSU")
        if (type(max_attempts) is not int or not 1 <= max_attempts <= 5
                or not .05 <= retry_seconds <= 2. or not .1 <= io_timeout <= 5.):
            raise ValueError("Invalid retry limits")
        if trace and worker_group is not None:
            raise ValueError("Trace the worker group instead of its recovery session")
        self._engine = engine
        self._controller = HandoverController(engine)
        self._owners = owners
        self._reader = object()
        self._keys = {owner.subject: IntelligenceKey(owner.subject, "serving") for owner in owners}
        self._publisher = self._link = None
        self._fresh = {}
        self._max_attempts = max_attempts
        self._retry_ns = int(retry_seconds * 1e9)
        self._io_timeout = io_timeout
        self._trace = trace
        self._worker_group = worker_group
        self._episode_attempts = self.attempts = self.timeouts = 0
        self.retired_sessions = self.reaped_workers = self.peak_queue = 0
        self.last_transport_stats = None
        self.last_receipt = None
        self.retry_at_ns = 0
        self.history = deque(maxlen=24)
        self._detected_ns = None
        self._transition(State.DISCONNECTED, "INITIAL")

    def _transition(self, state, reason):
        self.state, self.reason = state, reason
        self.history.append((state, reason, perf_counter_ns()))
        return state

    def _current(self):
        return all(self._controller.is_current(owner) for owner in self._owners)

    def _link_problem(self):
        link = self._link
        if link is None:
            return "DISCONNECTED"
        if link.failure is not None:
            return link.failure
        if not link.connected:
            return "DISCONNECTED"
        if link.worker_exited:
            return "WORKER_EXITED"

    def _fresh_now(self):
        wall = perf_counter_ns()
        return len(self._fresh) == len(self._keys) and all(
            self._engine.t < logical and wall < deadline for logical, deadline in self._fresh.values())

    @property
    def ready(self):
        """Read whether the last confirmed scoped availability is still usable."""
        if self.state not in _READY or self._link_problem() is not None:
            return False
        with self._engine.lock:
            return self._current() and self._fresh_now()

    def _retire(self, *, abort):
        if self._publisher is not None:
            self._publisher.close()
            self._publisher = None
        if self._link is None:
            return True
        link = self._link
        self.peak_queue = max(self.peak_queue, link.high_water)
        link.close(abort=abort)
        self.last_transport_stats = link.stats
        if not link.reaped:
            return False
        self.retired_sessions += 1
        if self._worker_group is None:
            self.reaped_workers += 1
        self._link = None
        return True

    def _reject(self, reason):
        self._fresh.clear()
        clean = self._retire(abort=True)
        return self._transition(State.REJECTED, reason if clean else "CLEANUP_INCOMPLETE")

    def _defer(self, reason, *, cold):
        self._fresh.clear()
        now = perf_counter_ns()
        if self._detected_ns is None:
            self._detected_ns = now
        if self._episode_attempts >= self._max_attempts:
            clean = self._retire(abort=True)
            return self._transition(State.EXHAUSTED, reason if clean else "CLEANUP_INCOMPLETE")
        self.retry_at_ns = now + self._retry_ns * max(1, self._episode_attempts)
        return self._transition(State.DISCONNECTED if cold else State.DEGRADED, reason)

    def _exchange(self, message, started):
        future = self._link.submit(message, logical_now=message.issued_at, ready_ns=started,
                                   prepared_ns=perf_counter_ns())
        if future is None:
            raise OSError(self._link.failure)
        return future.result(timeout=self._io_timeout)

    def _transport_error(self, exc):
        problem = self._link_problem() if self._link else None
        if problem in _SECURITY_REJECTIONS:
            return self._reject(problem)
        if isinstance(exc, (AuthenticationError, ProtocolError)) and self._link is None:
            return self._reject("AUTHENTICATION_FAILED" if isinstance(exc, AuthenticationError)
                                else "PROTOCOL_REJECTED")
        if isinstance(exc, TimeoutError):
            self.timeouts += 1
            return self._defer("TRANSPORT_TIMEOUT", cold=True)
        return self._defer(problem or "TRANSPORT_FAILED", cold=True)

    def _admission_failure(self, status, *, snapshot):
        if status in _SECURITY_REJECTIONS:
            return self._reject(status)
        # An unsuccessful snapshot may have hit an incompatible replica clock,
        # an unrepairable watermark or incomplete availability. Re-key on retry.
        return self._defer(status, cold=snapshot)

    def service(self):
        """Check the current session or make one due authoritative sync attempt."""
        if self.state in _TERMINAL:
            return self.state
        with self._engine.lock:
            current = self._current()
            fresh = self._fresh_now()
        if not current:
            return self._reject("STALE_OWNERSHIP")
        if self.state in _READY:
            problem = self._link_problem()
            if problem in _SECURITY_REJECTIONS:
                return self._reject(problem)
            if problem:
                return self._defer(problem, cold=True)
            if not fresh:
                return self._defer("INTELLIGENCE_EXPIRED", cold=False)
            return self.state
        if perf_counter_ns() < self.retry_at_ns:
            return self.state

        problem = self._link_problem() if self._link else None
        if problem in _SECURITY_REJECTIONS:
            return self._reject(problem)
        cold = self.state == State.DISCONNECTED or problem is not None
        if self._publisher is not None and self._engine.t >= self._publisher.grant.expires_at:
            cold = True
        started = perf_counter_ns()
        detected = started if self._detected_ns is None else self._detected_ns
        recovering = self._detected_ns is not None
        self.attempts += 1
        self._episode_attempts += 1
        self._transition(State.RECONCILING, "COLD" if cold else "WARM")
        if cold:
            if not self._retire(abort=True):
                return self._reject("CLEANUP_INCOMPLETE")
            with self._engine.lock:
                current = self._current()
                if current:
                    self._publisher = open_rsu_publisher(
                        self._engine, self._owners[0].rsu, self._reader, tuple(self._keys.values()),
                        expires_at=self._engine.t + 30.)
            if not current:
                return self._reject("STALE_OWNERSHIP")
            try:
                self._link = LoopbackPublisher(self._publisher.grant, io_timeout=self._io_timeout, trace=self._trace,
                                               group=self._worker_group)
            except (OSError, EOFError, ValueError) as exc:
                return self._transport_error(exc)
        try:
            with self._engine.lock:
                current = self._current()
                if current:
                    for key in self._keys.values():
                        self._publisher.refresh(key)
                    message = self._publisher.snapshot(self._reader)
        except ValueError:
            return self._defer("PUBLICATION_FAILED", cold=False)
        if not current:
            return self._reject("STALE_OWNERSHIP")
        if message is None or len(message.records) != len(self._keys):
            return self._defer("MISSING_INTELLIGENCE", cold=True)
        reconciled = perf_counter_ns()
        self._transition(State.RESYNCHRONIZING, "SNAPSHOT")
        try:
            receipt = self._exchange(message, reconciled)
        except (OSError, EOFError, ValueError) as exc:
            return self._transport_error(exc)
        if receipt["status"] != "APPLIED":
            return self._admission_failure(receipt["status"], snapshot=True)
        return self._confirm_snapshot(message, receipt, started, detected, reconciled, cold, recovering)

    def _confirm_snapshot(self, message, receipt, started, detected, reconciled, cold, recovering):
        deadline = receipt["readable_until"]
        if receipt["present"] != len(self._keys) or deadline is None:
            return self._defer("MISSING_INTELLIGENCE", cold=True)
        link = self._link
        problem = self._link_problem()
        if problem in _SECURITY_REJECTIONS:
            return self._reject(problem)
        if problem:
            return self._defer(problem, cold=True)
        engine = self._engine
        with engine.lock:
            current = self._current()
            if current:
                # The live authority, never a cached witness, supplies policy.
                records = dict(message.records)
                agrees = all(serving_values(engine, owner.subject, owner.rsu, engine.t) ==
                             records[self._keys[owner.subject]].values for owner in self._owners)
                if agrees:
                    policy = tuple((owner.subject, modeled_policy(engine, owner)) for owner in self._owners)
                    self._fresh = {key: (record.expires_at, deadline) for key, record in message.records}
                    if self._fresh_now():
                        self.last_receipt = RecoveryReceipt(
                            self._path(cold), len(self._keys), detected, started,
                            link.spawn_returned_ns if cold and self._worker_group is None else None,
                            link.authenticated_ns if cold else None,
                            link.connected_ns if cold else None, reconciled,
                            receipt["authenticated"] - receipt["arrived"], receipt["available"], perf_counter_ns(),
                            receipt["application_bytes"], receipt["frame_bytes"], policy)
                        self._episode_attempts = 0
                        self._detected_ns = None
                        self.retry_at_ns = 0
                        return self._transition(State.RESTORED if recovering else State.HEALTHY, "CONFIRMED")
        if not current:
            return self._reject("STALE_OWNERSHIP")
        if not agrees:
            return self._defer("INTELLIGENCE_CHANGED", cold=False)
        return self._defer("INTELLIGENCE_EXPIRED", cold=True)

    def _path(self, new_connection):
        if not new_connection:
            return "warm"
        return "rebind" if self._worker_group is not None else "cold"

    def publish(self, subject):
        """Refresh one authorized summary on change or at a freshness checkpoint."""
        key = self._keys[subject]
        if self.state not in _READY:
            return self.state
        if not self.ready:
            return self.service()
        started = perf_counter_ns()
        try:
            with self._engine.lock:
                current = self._current()
                if current:
                    message = self._publisher.refresh(key)
        except ValueError:
            return self._defer("PUBLICATION_FAILED", cold=False)
        if not current:
            return self._reject("STALE_OWNERSHIP")
        if message is None:
            return self.state
        try:
            receipt = self._exchange(message, started)
        except (OSError, EOFError, ValueError) as exc:
            return self._transport_error(exc)
        with self._engine.lock:
            current = self._current()
        if not current:
            return self._reject("STALE_OWNERSHIP")
        status = receipt["status"]
        if status in ("DUPLICATE", "STALE"):
            return self.state  # These receipts cannot extend a lease.
        if status != "APPLIED":
            return self._admission_failure(status, snapshot=False)
        record = message.records[0][1]
        if receipt["present"] != 1 or record is None or receipt["readable_until"] is None:
            return self._defer("MISSING_INTELLIGENCE", cold=False)
        self._fresh[key] = (record.expires_at, receipt["readable_until"])
        if not self.ready:
            return self.service()
        if self.state == State.RESTORED:
            self._transition(State.HEALTHY, "INCREMENTAL")
        return self.state

    def close(self):
        if self.state == State.CLOSED:
            return
        self._fresh.clear()
        clean = self._retire(abort=False)
        self._transition(State.CLOSED if clean else State.REJECTED, "CLOSED" if clean else "CLEANUP_INCOMPLETE")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
