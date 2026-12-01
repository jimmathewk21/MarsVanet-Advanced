"""Immutable claim content and trusted receipt contracts."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import isfinite
import re

CLAIM_SCHEMA = "marsnet.claim.v1"
COLLISION = "collision_lane_obstruction"
MAX_VALIDITY = 30.0
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")


def fields(value, required, optional=()):
    if type(value) is not dict or not set(required) <= value.keys() <= set(required) | set(optional):
        raise ValueError("Invalid object fields")


def identifier(value):
    if type(value) is not str or not IDENTIFIER.fullmatch(value):
        raise ValueError("Expected a bounded identifier")
    return value


def number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high or not isfinite(value):
        raise ValueError("Numeric value outside supported range")
    return float(value) or 0.0


def integer(value, low=0):
    if type(value) is not int or not low <= value < 2**53:
        raise ValueError("Invalid integer identifier")
    return value


@dataclass(frozen=True, slots=True)
class ClaimKey:
    run_id: int
    source_id: str
    episode: int
    claim_id: str


@dataclass(frozen=True, slots=True)
class Provenance:
    sender_id: str
    sender_episode: int
    ingress_rsu: str
    received_at: float


@dataclass(frozen=True, slots=True)
class LaneScope:
    coordinate_frame: str
    road_id: str
    lane_id: str
    bounds: tuple[float, float, float, float]


@dataclass(frozen=True, slots=True)
class Obstruction:
    blocked: bool
    subject_id: str | None = None


@dataclass(frozen=True, slots=True)
class ClaimContent:
    schema: str
    claim_id: str
    event_type: str
    scope: LaneScope
    observed_at: float
    time_uncertainty: float
    valid_from: float
    expires_at: float
    predicate: str
    values: Obstruction
    requested_urgency: bool
    supersedes: str | None


@dataclass(frozen=True, slots=True)
class Criticality:
    issuer: str
    policy_revision: str
    claim_key: ClaimKey
    approved_scope: LaneScope
    ingress_rsu: str
    valid_from: float
    expires_at: float


@dataclass(frozen=True, slots=True)
class Claim:
    key: ClaimKey
    content: ClaimContent
    provenance: Provenance
    content_digest: str
    criticality: Criticality | None = None


def parse_scope(scoped):
    fields(scoped, ("coordinate_frame", "road_id", "lane_id", "bounds"))
    box = scoped["bounds"]
    if scoped["coordinate_frame"] != "marsnet_map_m" or type(box) is not list or len(box) != 4:
        raise ValueError("Invalid frame or extent")
    bounds = tuple(number(v, -1e5, 1e5) for v in box)
    if not (bounds[0] < bounds[2] and bounds[1] < bounds[3]):
        raise ValueError("Expected nonempty ordered bounds")
    return LaneScope(scoped["coordinate_frame"], identifier(scoped["road_id"]),
                     identifier(scoped["lane_id"]), bounds)


def parse_claim(value, *, accusation=False):
    fields(value, ("schema", "claim_id", "event_type", "scope", "observed_at", "valid_from",
                   "expires_at", "predicate", "values", "requested_urgency"),
           ("time_uncertainty", "supersedes"))
    if value["schema"] != CLAIM_SCHEMA or value["event_type"] != COLLISION or value["predicate"] != COLLISION:
        raise ValueError("Unsupported claim schema, event type or predicate")
    claim_id = identifier(value["claim_id"])
    supersedes = identifier(value["supersedes"]) if "supersedes" in value else None
    if supersedes == claim_id:
        raise ValueError("A correction requires a new claim ID")
    scope = parse_scope(value["scope"])

    observed, start, end = (number(value[k], 0, 1e9) for k in ("observed_at", "valid_from", "expires_at"))
    uncertainty = number(value.get("time_uncertainty", 0), 0, 5)
    if not start <= observed < end or end - start > MAX_VALIDITY:
        raise ValueError("Invalid claim observation or validity interval")

    required = ("blocked", "subject_id") if accusation else ("blocked",)
    values = value["values"]
    fields(values, required)
    if type(values["blocked"]) is not bool or type(value["requested_urgency"]) is not bool:
        raise ValueError("Expected boolean claim values")
    subject = identifier(values["subject_id"]) if accusation else None
    return ClaimContent(CLAIM_SCHEMA, claim_id, COLLISION, scope, observed, uncertainty, start, end, COLLISION,
                        Obstruction(values["blocked"], subject), value["requested_urgency"], supersedes)


def claim_digest(key, semantic_class, content):
    canonical = json.dumps((asdict(key), semantic_class, asdict(content)), sort_keys=True,
                           separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return sha256(canonical).hexdigest()
