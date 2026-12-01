"""Bounded wire contracts for explicit witness queries and replies."""
from dataclasses import asdict, dataclass
import json

from .claims import COLLISION, fields, identifier, integer, number, parse_scope
from .messages import decode_wire
from .observations import Capture, EvidenceScope, parse_capture

MAX_OBSERVATION_BYTES = 1536
MAX_QUERY_BYTES = 768
MAX_REPLY_BYTES = 4096
MAX_REPLY_CAPTURES = 4
QUERY_SCHEMA = "marsnet.witness_query.v1"
REPLY_SCHEMA = "marsnet.witness_reply.v1"


@dataclass(frozen=True, slots=True)
class WitnessQuery:
    schema: str
    run_id: int
    query_id: str
    investigation_id: str
    witness_id: str
    episode: int
    scope: EvidenceScope
    requested_fields: tuple[str, ...]
    deadline: float


@dataclass(frozen=True, slots=True)
class WitnessReply:
    schema: str
    run_id: int
    query_id: str
    responder_id: str
    episode: int
    responded_at: float
    status: str
    reason: str | None
    observations: tuple[Capture, ...]


def encode_wire(record):
    return json.dumps(asdict(record), separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def decode_query(wire):
    obj = decode_wire(wire, MAX_QUERY_BYTES)
    fields(obj, ("schema", "run_id", "query_id", "investigation_id", "witness_id", "episode", "scope",
                 "requested_fields", "deadline"))
    scope = obj["scope"]
    fields(scope, ("predicate", "lane", "start", "end"))
    if (obj["schema"] != QUERY_SCHEMA or obj["requested_fields"] != ["captures"]
            or scope["predicate"] != COLLISION):
        raise ValueError("Unsupported query schema, predicate or requested fields")
    start = number(scope["start"], 0, 1e9)
    end = number(scope["end"], start, min(1e9, start + 10))
    return WitnessQuery(QUERY_SCHEMA, integer(obj["run_id"]), identifier(obj["query_id"]),
                        identifier(obj["investigation_id"]), identifier(obj["witness_id"]), integer(obj["episode"], 1),
                        EvidenceScope(COLLISION, parse_scope(scope["lane"]), start, end), ("captures",),
                        number(obj["deadline"], end, 1e9))


def decode_reply(wire):
    obj = decode_wire(wire, MAX_REPLY_BYTES)
    fields(obj, ("schema", "run_id", "query_id", "responder_id", "episode", "responded_at", "status", "reason",
                 "observations"))
    captures = obj["observations"]
    if obj["schema"] != REPLY_SCHEMA or type(captures) is not list or len(captures) > MAX_REPLY_CAPTURES:
        raise ValueError("Unsupported reply schema or evidence count")
    status, reason = obj["status"], obj["reason"]
    if not ((status == "observations" and captures and reason is None)
            or (status == "unknown" and not captures and reason in ("no_applicable_capture", "unavailable"))
            or (status == "refused" and not captures and reason == "refused")):
        raise ValueError("Invalid reply disposition")
    records = tuple(parse_capture(value) for value in captures)
    if len({capture.key for capture in records}) != len(records):
        raise ValueError("Duplicate captures in reply")
    return WitnessReply(REPLY_SCHEMA, integer(obj["run_id"]), identifier(obj["query_id"]),
                        identifier(obj["responder_id"]), integer(obj["episode"], 1),
                        number(obj["responded_at"], 0, 1e9), status, reason, records)
