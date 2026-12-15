"""Bounded, in-process controller publication and RSU replicas.

The application owns the issuer object and assigns opaque reader capabilities.
Callers serialize stream operations in one clock domain. No transport is exposed.
"""

from dataclasses import dataclass, replace
import json
import re
from uuid import uuid4

from .enforcement import ObservationRef

SCHEMA = "marsnet.rsu.intelligence.v1"
MAX_SUBJECT_RECORDS = 128
MAX_REGIONS = 32
MAX_RECORD_BYTES = 768
MAX_LEASE_SECONDS = 120
# Each payload contains only the named scalar fields, in this order.
FIELDS = {
    "serving": ("trust_mode", "reputation", "confidence", "m2_state", "m2_until", "m3_kbps"),
    "traffic": ("m2_state", "coverage", "observation", "valid"),
    "candidate": ("reputation", "confidence", "outcome"),
    "regional": ("rate_per_1000_hours", "alpha", "status"),
    "m4": ("disposition",),
}
CLASSIFICATION = {
    "serving": "serving", "traffic": "research", "candidate": "research",
    "regional": "research", "m4": "advisory",
}
PROVENANCE = {
    "serving": "sim-policy", "traffic": "stage2-medium", "candidate": "stage5-candidate",
    "regional": "stage5-region", "m4": "stage4-verdict",
}
_IDENTIFIER = re.compile(r"[A-Za-z0-9_.:-]{1,48}")


def _identifier(value):
    return type(value) is str and _IDENTIFIER.fullmatch(value) is not None


def _number(value, low=0, high=1e12):
    return type(value) in (int, float) and low <= value <= high


def _version(value):
    return type(value) is int and 0 <= value < 2**53


def _key(value):
    return (type(value) is IntelligenceKey and _identifier(value.subject)
            and _identifier(value.kind) and value.kind in FIELDS)


def _observed(record):
    return record.evidence.observed_at, record.evidence.sequence


@dataclass(frozen=True, slots=True)
class IntelligenceKey:
    subject: str
    kind: str


@dataclass(frozen=True, slots=True)
class Summary:
    evidence: ObservationRef
    expires_at: float
    values: tuple


@dataclass(frozen=True, slots=True)
class Publication:
    issuer: str
    rsu: str
    stream_id: str
    generation: int
    version: int
    issued_at: float
    snapshot: bool
    records: tuple[tuple[IntelligenceKey, Summary | None], ...]
    schema: str = SCHEMA


def encode_publication(message):
    records = [({"subject": key.subject, "kind": key.kind}, _encode_summary(key.kind, record))
               for key, record in message.records]
    data = dict(issuer=message.issuer, rsu=message.rsu, stream_id=message.stream_id,
                generation=message.generation, version=message.version, issued_at=message.issued_at,
                snapshot=message.snapshot, records=records, schema=message.schema)
    if not message.snapshot:
        data["classification"] = CLASSIFICATION[message.records[0][0].kind]
    encoded = json.dumps(data, separators=(",", ":"), allow_nan=False).encode("ascii")
    if not message.snapshot and len(encoded) > MAX_RECORD_BYTES:
        raise ValueError("Update exceeds the routine encoding budget")
    return encoded


def _encode_summary(kind, record):
    if record is None:
        return None
    ref = record.evidence
    return dict(evidence=dict(producer=ref.producer, generation=ref.generation, sequence=ref.sequence,
                              observed_at=ref.observed_at),
                expires_at=record.expires_at, values=dict(zip(FIELDS[kind], record.values)))


def encode_update(update):
    """Encode one incremental update with its derived classification."""
    if update.snapshot or len(update.records) != 1:
        raise ValueError("Expected one incremental update")
    return encode_publication(update)


def decode_publication(payload):
    """Reconstruct typed records. Scope and freshness are checked by admission."""
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate publication field")
        return result

    try:
        data = json.loads(payload, object_pairs_hook=unique)
        snapshot = data["snapshot"]
        records = data.pop("records")
        classification = data.pop("classification", None)
        if type(records) is not list or len(records) > MAX_SUBJECT_RECORDS + MAX_REGIONS:
            raise ValueError("Excess publication records")
        if snapshot is False and (len(payload) > MAX_RECORD_BYTES or len(records) != 1):
            raise ValueError("Invalid incremental update")
        rows = []
        for key_data, record in records:
            key = IntelligenceKey(**key_data)
            if not _key(key) or (snapshot is False and classification != CLASSIFICATION[key.kind]):
                raise ValueError("Invalid publication classification")
            if record is not None:
                values = record.pop("values")
                if type(values) is not dict or set(values) != set(FIELDS[key.kind]):
                    raise ValueError("Invalid publication fields")
                record["values"] = tuple(values[name] for name in FIELDS[key.kind])
                record["evidence"] = ObservationRef(**record["evidence"])
                record = Summary(**record)
            rows.append((key, record))
        if snapshot is True and classification is not None:
            raise ValueError("Snapshot contains a record classification")
        return Publication(records=tuple(rows), **data)
    except (AttributeError, KeyError, TypeError, RecursionError) as exc:
        raise ValueError("Malformed publication") from exc


def _valid_values(kind, values):
    if (type(values) is not tuple or len(values) != len(FIELDS[kind])
            or any(type(value) not in (str, int, float, bool, type(None)) for value in values)):
        return False
    optional = lambda value, limit: value is None or _number(value, high=limit)
    if kind == "serving":
        mode, score, confidence, m2, deadline, rate = values
        return (mode in ("legacy", "adaptive") and optional(score, 1) and optional(confidence, 1)
                and m2 in ("DISABLED", "NORMAL", "METER", "BLOCK")
                and optional(deadline, 1e12) and optional(rate, 50000)
                and (deadline is not None) == (m2 in ("METER", "BLOCK")))
    if kind == "traffic":
        state, coverage, observation, valid = values
        return (_identifier(state) and _number(coverage, high=1)
                and _identifier(observation) and type(valid) is bool)
    if kind == "candidate":
        score, confidence, outcome = values
        return _number(score, high=1) and _number(confidence, high=1) and _identifier(outcome)
    if kind == "regional":
        rate, alpha, status = values
        return optional(rate, 1e12) and optional(alpha, 1) and _identifier(status)
    return _identifier(values[0])


@dataclass(frozen=True, slots=True)
class IntelligenceGrant:
    issuer: str
    rsu: str
    generation: int
    stream_id: str
    keys: tuple[IntelligenceKey, ...]
    started_at: float
    expires_at: float


class IntelligenceScope:
    """Shared admission rules for the authority and an authenticated replica."""

    def __init__(self, grant, reader, clock, visible):
        issuer, rsu, generation = grant.issuer, grant.rsu, grant.generation
        keys, now, expires_at = grant.keys, grant.started_at, grant.expires_at
        if not (_identifier(issuer) and _identifier(rsu) and _version(generation)
                and _identifier(grant.stream_id)
                and type(keys) is tuple and 0 < len(keys) <= MAX_SUBJECT_RECORDS + MAX_REGIONS
                and _number(now) and _number(expires_at)
                and 0 < expires_at - now <= MAX_LEASE_SECONDS and reader is not None):
            raise ValueError("Invalid publication grant")
        if not all(_key(key) for key in keys):
            raise ValueError("Invalid publication keys")
        regions = sum(key.kind == "regional" for key in keys)
        if len(set(keys)) != len(keys) or regions > MAX_REGIONS or len(keys) - regions > MAX_SUBJECT_RECORDS:
            raise ValueError("Publication grant exceeds its record limits")
        self.issuer, self.rsu, self.generation = issuer, rsu, generation
        self.grant = grant
        self.stream_id = grant.stream_id
        self._reader, self._expires_at = reader, expires_at
        self._clock, self._visible = clock, visible
        self._started_at = now
        self._keys = frozenset(keys)
        self._closed = False

    def permits(self, reader, key, now):
        return (reader is self._reader and not self._closed and now < self._expires_at
                and _key(key) and key in self._keys and self._visible(key))

    def valid(self, key, record, issued_at):
        if type(record) is not Summary or type(record.evidence) is not ObservationRef:
            return False
        ref = record.evidence
        return (type(ref.producer) is str and ref.producer == PROVENANCE[key.kind]
                and _version(ref.generation) and ref.generation == self.generation
                and _version(ref.sequence) and _number(ref.observed_at, high=issued_at)
                and _number(record.expires_at, high=self._expires_at)
                and issued_at < record.expires_at and _valid_values(key.kind, record.values)
                and (key.kind != "serving" or record.values[4] is None
                     or record.expires_at <= record.values[4]))


class IntelligencePublisher(IntelligenceScope):
    """One authoritative revision stream for a fixed consumer grant."""

    def __init__(self, issuer, rsu, generation, reader, keys, expires_at, clock, visible, capture):
        grant = IntelligenceGrant(issuer, rsu, generation, uuid4().hex, keys, clock(), expires_at)
        super().__init__(grant, reader, clock, visible)
        self._capture = capture
        self._records = {}
        self._evidence = {}
        self._version = 0

    def close(self):
        self._closed = True
        self._records.clear()
        self._evidence.clear()

    def _message(self, now, snapshot, records):
        return Publication(self.issuer, self.rsu, self.stream_id, self.generation,
                           self._version, now, snapshot, records)

    def refresh(self, key):
        """Call on a relevant change or at a bounded freshness checkpoint."""
        now = self._clock()
        if self._closed or now >= self._expires_at or not _key(key) or key not in self._keys:
            return None
        record = self._capture(key, now) if self._visible(key) else None
        if record is not None:
            record = replace(record, expires_at=min(record.expires_at, self._expires_at))
            if record.expires_at <= now:
                record = None
            elif not self.valid(key, record, now):
                raise ValueError("Invalid intelligence summary from controller")
            elif key in self._evidence and _observed(record) < self._evidence[key]:
                return None
        previous = self._records.get(key)
        if record == previous:
            return None
        if (key.kind == "serving" and record is not None and previous is not None
                and record.values == previous.values
                and now < (previous.evidence.observed_at + previous.expires_at) / 2):
            return None
        if record is None:
            self._records.pop(key, None)
        else:
            self._records[key] = record
            self._evidence[key] = _observed(record)
        self._version += 1
        return self._message(now, False, ((key, record),))

    def snapshot(self, reader):
        """Return only prepared, current records. Refresh granted keys before initial sync."""
        now = self._clock()
        if reader is not self._reader or self._closed or now >= self._expires_at:
            return None
        rows = tuple((key, record) for key, record in self._records.items()
                     if self.permits(reader, key, now) and now < record.expires_at)
        return self._message(now, True, rows)


class RSUIntelligenceCache:
    """Latest authorized records plus a stream watermark. No mutation of serving state."""

    def __init__(self, publisher, reader):
        self._publisher, self._reader = publisher, reader
        self._version = -1
        self._records = {}
        self._evidence = {}
        self._last = None
        self.needs_snapshot = True

    def _gap(self, version):
        self._version = version
        self._records.clear()
        self._last = None
        self.needs_snapshot = True

    def invalidate(self):
        """Hide disconnected or stale state until the next scoped snapshot."""
        self._gap(self._version)

    def admit(self, issuer, message):
        publisher = self._publisher
        now = publisher._clock()
        if (issuer is not publisher or self._reader is not publisher._reader
                or publisher._closed or now >= publisher._expires_at):
            return "UNAUTHORIZED"
        if (type(message) is not Publication or type(message.schema) is not str or message.schema != SCHEMA
                or not all(_identifier(value) for value in (message.issuer, message.rsu, message.stream_id))
                or (message.issuer, message.rsu, message.stream_id, message.generation)
                != (publisher.issuer, publisher.rsu, publisher.stream_id, publisher.generation)
                or not _version(message.generation) or not _version(message.version)
                or not _number(message.issued_at, low=publisher._started_at, high=now)
                or type(message.snapshot) is not bool
                or type(message.records) is not tuple
                or len(message.records) > len(publisher._keys)
                or (not message.snapshot and len(message.records) != 1)):
            return "INVALID"
        version = message.version
        if version < self._version:
            return "STALE"
        if version == self._version and not self.needs_snapshot and message == self._last:
            return "DUPLICATE"
        rows = {}
        for pair in message.records:
            if type(pair) is not tuple or len(pair) != 2:
                return "INVALID"
            key, record = pair
            if not _key(key) or key not in publisher._keys:
                return "UNAUTHORIZED"
            if key in rows or (message.snapshot and record is None):
                return "INVALID"
            if record is not None:
                if not publisher.permits(self._reader, key, now):
                    return "UNAUTHORIZED"
                if not publisher.valid(key, record, message.issued_at):
                    return "INVALID"
                if now >= record.expires_at:
                    return "EXPIRED"
                if key in self._evidence and _observed(record) < self._evidence[key]:
                    return "STALE_EVIDENCE"
            rows[key] = record
        if version == self._version and not self.needs_snapshot:
            if message.snapshot and rows == self._records:
                return "DUPLICATE"
            if not message.snapshot:
                if (self._last is not None and self._last.snapshot
                        and all(self._records.get(key) == record for key, record in rows.items())):
                    return "DUPLICATE"
                self._gap(version)
                return "CONFLICT"
            # A same-version snapshot can omit expired or revoked records,
            # but cannot replace or add current state at that revision.
            if (any(self._records.get(key) != record for key, record in rows.items())
                    or any(key not in rows and now < record.expires_at
                           and publisher.permits(self._reader, key, now)
                           for key, record in self._records.items())):
                self._gap(version)
                return "CONFLICT"
        if message.snapshot:
            self._records = rows
            self.needs_snapshot = False
        elif self.needs_snapshot or version != self._version + 1:
            self._gap(version)
            return "GAP"
        else:
            key, record = message.records[0]
            if record is None:
                self._records.pop(key, None)
            else:
                self._records[key] = record
        self._version, self._last = version, message
        for key, record in rows.items():
            if record is not None:
                self._evidence[key] = _observed(record)
        return "APPLIED"

    def read(self, reader, key, *, classification):
        now = self._publisher._clock()
        if (reader is not self._reader or not self._publisher.permits(reader, key, now)
                or CLASSIFICATION[key.kind] != classification or self.needs_snapshot):
            return None
        record = self._records.get(key)
        if record is not None and now >= record.expires_at:
            del self._records[key]
            return None
        return record
