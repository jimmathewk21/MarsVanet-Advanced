"""Bounded run-local claim storage. The controller serializes access."""
from collections import Counter
from dataclasses import dataclass, replace

from .claims import Claim
from .messages import ApplicationMessage


@dataclass(frozen=True, slots=True)
class RegistryLimits:
    claims: int = 128
    per_source: int = 16
    payload_bytes: int = 128 * 1024
    identities: int = 512
    identities_per_source: int = 64
    offers_per_tick: int = 8

    def __post_init__(self):
        for value, upper in ((self.claims, 128), (self.per_source, self.claims),
                             (self.payload_bytes, 128 * 1024), (self.identities, 512),
                             (self.identities_per_source, self.identities), (self.offers_per_tick, 8)):
            if type(value) is not int or not 0 < value <= upper:
                raise ValueError("Claim registry limit out of range")


@dataclass(frozen=True, slots=True)
class StoredClaim:
    claim: Claim
    message: ApplicationMessage
    wire_bytes: int


class ClaimRegistry:
    def __init__(self, limits):
        self.limits = limits
        self._claims = {}
        self._digests = {}
        self._superseded = set()
        self._source_counts = Counter()
        self._identity_counts = Counter()
        self.retained_bytes = 0

    def _discard(self, key):
        item = self._claims.pop(key, None)
        if item is not None:
            self.retained_bytes -= item.wire_bytes
            self._source_counts[key.source_id] -= 1

    def prune(self, active, now):
        for key, item in tuple(self._claims.items()):
            if key.source_id not in active or item.claim.content.expires_at <= now:
                self._discard(key)

    def get(self, key, now):
        item = self._claims.get(key)
        return item if item is not None and now < item.claim.content.expires_at else None

    def by_source(self, run_id, source_id, episode, now):
        return tuple(item.claim for key, item in self._claims.items()
                     if (key.run_id, key.source_id, key.episode) == (run_id, source_id, episode)
                     and now < item.claim.content.expires_at)

    def admit(self, claim, message, wire_bytes):
        key = claim.key
        existing = self._digests.get(key)
        if existing is not None:
            return "duplicate" if existing == claim.content_digest else "claim_id_conflict"
        previous = claim.content.supersedes
        prior = replace(key, claim_id=previous) if previous else None
        if prior is not None and (prior not in self._digests or prior in self._superseded):
            return "invalid_supersession"
        if (len(self._digests) >= self.limits.identities
                or self._identity_counts[key.source_id] >= self.limits.identities_per_source):
            return "identity_capacity"
        replaced = self._claims.get(prior)
        if (len(self._claims) - bool(replaced) >= self.limits.claims
                or self._source_counts[key.source_id] - bool(replaced) >= self.limits.per_source
                or self.retained_bytes + wire_bytes - (replaced.wire_bytes if replaced else 0)
                > self.limits.payload_bytes):
            return "registry_capacity"
        if prior is not None:
            self._superseded.add(prior)
            self._discard(prior)
        self._digests[key] = claim.content_digest
        self._identity_counts[key.source_id] += 1
        self._claims[key] = StoredClaim(claim, message, wire_bytes)
        self._source_counts[key.source_id] += 1
        self.retained_bytes += wire_bytes
        return "accepted"

    def attach_criticality(self, item, grant):
        claim = replace(item.claim, criticality=grant)
        self._claims[claim.key] = replace(item, claim=claim)
        return claim
