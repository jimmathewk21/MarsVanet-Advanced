"""Transport-neutral policy decisions and a bounded adapter submission contract."""

from dataclasses import dataclass
from typing import Callable, NamedTuple


class Meter(NamedTuple):
    rule_id: str
    owner: str
    rate_kbps: int
    expires_at: float | None = None


class PolicyDecision(NamedTuple):
    action: str
    rule_id: str
    reason: str
    meters: tuple[Meter, ...]
    rate_kbps: int | None
    expires_at: float | None


def decide(static, meters, block_id, block_deadline, *, safety, static_disabled):
    """Resolve already-qualified policies, without inspecting or altering a backend."""
    limiting = min(meters, key=lambda meter: meter.rate_kbps, default=None)
    deadline = None
    if static and static["action"] == "DROP":
        action, rule = "DROP", static["id"]
        reason = "Selected static DROP precedes detection and dynamic protection."
    elif block_id is not None:
        action, rule, deadline = "DROP", block_id, block_deadline
        reason = "M2 temporary block is active until its simulation deadline."
    elif limiting:
        action, rule = "METER", limiting.rule_id
        reason = "All applicable independent budgets must admit the packet."
        deadlines = [meter.expires_at for meter in meters if meter.expires_at is not None]
        deadline = min(deadlines, default=None)
    else:
        action = "ALLOW"
        rule = "system-safety" if safety else static["id"] if static else "system-forward"
        reason = "No applicable dynamic restriction."
    if static_disabled:
        reason += " Matching static rules are inactive because M1 is disabled."
    return PolicyDecision(action, rule, reason, meters, limiting.rate_kbps if limiting else None, deadline)


@dataclass(frozen=True, slots=True)
class ObservationRef:
    """Reference to admitted evidence in one authority's clock and generation."""

    producer: str
    generation: int
    sequence: int
    observed_at: float


@dataclass(frozen=True, slots=True)
class ActionRequest:
    evidence: ObservationRef
    target: str
    action: str
    rule_id: str
    expires_at: float
    rate_kbps: int | None = None


@dataclass(frozen=True, slots=True)
class ActionResult:
    """Backend status alone carries no independent evidence of packet treatment."""

    status: str
    at: float
    reason: str = ""


class ActionBoundary:
    """Serialize calls per authorized producer and generation before using this gate.

    The clock is shared with the admitted observation. Advance generations by
    replacing the gate only after the authority has fenced the old generation.
    """

    def __init__(self, producer: str, generation: int, target: str):
        self.producer = producer
        self.generation = generation
        self.target = target
        self.latest = -1

    def submit(
        self, request: ActionRequest, now: float,
        execute: Callable[[ActionRequest], ActionResult] | None,
    ) -> ActionResult:
        if type(request) is not ActionRequest or type(request.evidence) is not ObservationRef:
            return ActionResult("REJECTED", now, "INVALID_OBSERVATION")
        evidence = request.evidence
        if (type(evidence.producer) is not str or evidence.producer != self.producer
                or type(evidence.generation) is not int or evidence.generation != self.generation
                or type(request.target) is not str or request.target != self.target):
            return ActionResult("REJECTED", now, "SCOPE")
        if (type(evidence.sequence) is not int or evidence.sequence < 0
                or not all(type(value) in (int, float) and -float("inf") < value < float("inf")
                           for value in (now, evidence.observed_at, request.expires_at))
                or evidence.observed_at > now or request.expires_at <= evidence.observed_at):
            return ActionResult("REJECTED", now, "INVALID_OBSERVATION")
        if evidence.sequence <= self.latest:
            return ActionResult("REJECTED", now, "STALE_OR_DUPLICATE")
        self.latest = evidence.sequence
        if now >= request.expires_at:
            return ActionResult("REJECTED", now, "EXPIRED")
        if request.action not in ("ALLOW", "DROP", "METER"):
            return ActionResult("REJECTED", now, "UNSUPPORTED_ACTION")
        if (not isinstance(request.target, str) or not request.target
                or not isinstance(request.rule_id, str) or not request.rule_id
                or (request.action == "METER"
                    and (type(request.rate_kbps) is not int or request.rate_kbps <= 0))
                or (request.action != "METER" and request.rate_kbps is not None)):
            return ActionResult("REJECTED", now, "INVALID_ACTION")
        if execute is None:
            return ActionResult("UNAVAILABLE", now, "NO_ADAPTER")
        try:
            result = execute(request)
        except OSError:
            return ActionResult("FAILED", now, "ADAPTER_IO")
        if (not isinstance(result, ActionResult)
                or result.status not in ("ACCEPTED", "APPLIED", "FAILED", "UNAVAILABLE", "REJECTED")
                or type(result.at) not in (int, float) or not now <= result.at < float("inf")
                or (result.status in ("ACCEPTED", "APPLIED") and result.at >= request.expires_at)):
            return ActionResult("FAILED", now, "INVALID_RECEIPT")
        return result
