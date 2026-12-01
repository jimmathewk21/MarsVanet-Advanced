"""Strict, bounded application wire parsing. Transport metadata is supplied by ingress."""
from dataclasses import dataclass
from enum import Enum
import json

from .claims import ClaimContent, Provenance, fields, identifier, integer, number, parse_claim

MESSAGE_SCHEMA = "marsnet.message.v1"
APPLICATION_TRAFFIC = "APP_DATA"
APPLICATION_PORT = 9010
MAX_MESSAGE_BYTES = 2048


class SemanticClass(str, Enum):
    CASUAL = "casual"
    TELEMETRY = "routine_telemetry"
    FACTUAL = "factual_claim"
    EMERGENCY = "emergency_claim"
    ACCUSATION = "accusation"


class TransportClass(str, Enum):
    APPLICATION_DATA = "application_data"


@dataclass(frozen=True, slots=True)
class Casual:
    text: str


@dataclass(frozen=True, slots=True)
class Telemetry:
    sampled_at: float
    speed_mps: float


@dataclass(frozen=True, slots=True)
class ApplicationMessage:
    schema: str
    message_id: str
    semantic_class: SemanticClass
    transport_class: TransportClass
    run_id: int
    source_id: str
    episode: int
    created_at: float
    payload: Casual | Telemetry | ClaimContent


@dataclass(frozen=True, slots=True)
class DeliveredMessage:
    message: ApplicationMessage
    origin_ingress: Provenance
    relay_ingress: Provenance | None = None


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON fields")
    return result


def decode_wire(wire, limit):
    if type(wire) is not bytes or not 1 <= len(wire) <= limit:
        raise ValueError("Application message outside payload byte limit")
    try:
        return json.loads(wire.decode("utf-8"), object_pairs_hook=_unique_fields)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("Malformed application message") from error


def parse_message(wire):
    value = decode_wire(wire, MAX_MESSAGE_BYTES)
    fields(value, ("schema", "message_id", "semantic_class", "transport_class", "run_id",
                   "source_id", "episode", "created_at", "payload"))
    if value["schema"] != MESSAGE_SCHEMA:
        raise ValueError("Unsupported message schema")
    semantic = SemanticClass(value["semantic_class"])
    transport = TransportClass(value["transport_class"])
    payload = value["payload"]
    created = number(value["created_at"], 0, 1e9)
    if semantic is SemanticClass.CASUAL:
        fields(payload, ("text",))
        body = payload["text"]
        if type(body) is not str or not body.strip() or len(body) > 256 or any(
                0xD800 <= ord(ch) <= 0xDFFF for ch in body):
            raise ValueError("Expected bounded text")
        payload = Casual(body)
    elif semantic is SemanticClass.TELEMETRY:
        fields(payload, ("sampled_at", "speed_mps"))
        payload = Telemetry(number(payload["sampled_at"], 0, created), number(payload["speed_mps"], 0, 200))
    else:
        payload = parse_claim(payload, accusation=semantic is SemanticClass.ACCUSATION)
        if payload.observed_at > created or (semantic is SemanticClass.EMERGENCY and not payload.requested_urgency):
            raise ValueError("Invalid claim observation time or missing urgency request")
    return ApplicationMessage(MESSAGE_SCHEMA, identifier(value["message_id"]), semantic, transport,
                              integer(value["run_id"]), identifier(value["source_id"]),
                              integer(value["episode"], 1), created, payload)
