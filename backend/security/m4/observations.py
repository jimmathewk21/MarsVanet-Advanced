"""Truth-free capture, receipt and applicability contracts."""
from dataclasses import dataclass
from enum import Enum

from .claims import COLLISION, Claim, LaneScope, Provenance, fields, identifier, integer, number, parse_scope

OBSERVATION_SCHEMA = "marsnet.observation.v1"
MAX_CAPTURE_AGE = 30.0


class Reading(str, Enum):
    OBSTRUCTION = "obstruction"
    CHECKED_CLEAR = "checked_clear"
    UNKNOWN = "unknown"
    HEARSAY = "hearsay"


@dataclass(frozen=True, slots=True)
class CaptureKey:
    run_id: int
    source_id: str
    episode: int
    capture_id: str


@dataclass(frozen=True, slots=True)
class SensorPose:
    run_id: int
    source_id: str
    episode: int
    at: float
    position: tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Coverage:
    scope: LaneScope
    position: tuple[float, float, float]
    covered_from: float
    covered_to: float
    capable: bool


@dataclass(frozen=True, slots=True)
class Capture:
    schema: str
    key: CaptureKey  # Root capture identity, unchanged by transport.
    observation_id: str
    sensor_id: str
    predicate: str
    coverage: Coverage
    captured_at: float
    available_at: float
    expires_at: float
    reading: Reading
    measured_scope: LaneScope | None
    quality: float
    uncertainty_m: float


@dataclass(frozen=True, slots=True)
class Observation:
    capture: Capture
    origin: Provenance
    relays: tuple[Provenance, ...] = ()


@dataclass(frozen=True, slots=True)
class EvidenceScope:
    predicate: str
    lane: LaneScope
    start: float
    end: float

    @classmethod
    def from_claim(cls, claim: Claim):
        content = claim.content
        return cls(content.predicate, content.scope,
                   max(content.valid_from, content.observed_at - content.time_uncertainty),
                   min(content.expires_at, content.observed_at + content.time_uncertainty))


def same_lane(a, b):
    return (a.coordinate_frame, a.road_id, a.lane_id) == (b.coordinate_frame, b.road_id, b.lane_id)


def overlaps(a, b):
    ax, ay, aw, ah = a.bounds
    bx, by, bw, bh = b.bounds
    return same_lane(a, b) and max(ax, bx) < min(aw, bw) and max(ay, by) < min(ah, bh)


def contains(outer, inner, margin=0):
    x0, y0, x1, y1 = outer.bounds
    a0, b0, a1, b1 = inner.bounds
    return (same_lane(outer, inner) and x0 <= a0 - margin and y0 <= b0 - margin
            and x1 >= a1 + margin and y1 >= b1 + margin)


def coverage_overlaps(coverage, scope):
    return (overlaps(coverage.scope, scope.lane)
            and max(coverage.covered_from, scope.start) <= min(coverage.covered_to, scope.end))


def applicability(capture, scope):
    coverage = capture.coverage
    if capture.predicate != scope.predicate or not coverage_overlaps(coverage, scope):
        return "outside_scope"
    if capture.reading in (Reading.UNKNOWN, Reading.HEARSAY):
        return "unknown"
    if capture.reading is Reading.OBSTRUCTION:
        if not overlaps(capture.measured_scope, scope.lane):
            return "outside_scope"
        return "usable" if contains(scope.lane, capture.measured_scope, capture.uncertainty_m) else "ambiguous"
    full_time = coverage.covered_from <= scope.start <= scope.end <= coverage.covered_to
    return ("usable" if full_time and contains(coverage.scope, scope.lane, capture.uncertainty_m)
            else "ambiguous")


def parse_capture(obj):
    fields(obj, ("schema", "key", "observation_id", "sensor_id", "predicate", "coverage", "captured_at",
                 "available_at", "expires_at", "reading", "measured_scope", "quality", "uncertainty_m"))
    if obj["schema"] != OBSERVATION_SCHEMA or obj["predicate"] != COLLISION:
        raise ValueError("Unsupported observation schema or predicate")
    key = obj["key"]
    fields(key, ("run_id", "source_id", "episode", "capture_id"))
    identity = CaptureKey(integer(key["run_id"]), identifier(key["source_id"]),
                          integer(key["episode"], 1), identifier(key["capture_id"]))
    view = obj["coverage"]
    fields(view, ("scope", "position", "covered_from", "covered_to", "capable"))
    xyz = view["position"]
    if type(xyz) is not list or len(xyz) != 3 or type(view["capable"]) is not bool:
        raise ValueError("Invalid coverage")
    coverage = Coverage(parse_scope(view["scope"]),
                        (number(xyz[0], -1e5, 1e5), number(xyz[1], -1e5, 1e5), number(xyz[2], 0, 360)),
                        number(view["covered_from"], 0, 1e9), number(view["covered_to"], 0, 1e9), view["capable"])
    captured, available, expires = (number(obj[k], 0, 1e9) for k in ("captured_at", "available_at", "expires_at"))
    if not (captured - MAX_CAPTURE_AGE <= coverage.covered_from <= coverage.covered_to <= captured
            <= available < expires <= captured + MAX_CAPTURE_AGE):
        raise ValueError("Invalid observation times")
    reading = Reading(obj["reading"])
    measured = parse_scope(obj["measured_scope"]) if obj["measured_scope"] is not None else None
    if reading is Reading.OBSTRUCTION:
        if not coverage.capable or measured is None or not contains(coverage.scope, measured):
            raise ValueError("Obstruction requires applicable measured extent")
    elif (measured is not None or (reading is Reading.CHECKED_CLEAR and not coverage.capable)
          or (reading is Reading.HEARSAY and coverage.capable)):
        raise ValueError("Invalid measured extent or clearance")
    return Capture(OBSERVATION_SCHEMA, identity, identifier(obj["observation_id"]), identifier(obj["sensor_id"]),
                   COLLISION, coverage, captured, available, expires, reading, measured,
                   number(obj["quality"], 0, 1), number(obj["uncertainty_m"], 0, 100))
