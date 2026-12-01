"""Post-delivery validation and an isolated future scheduler handoff adapter."""
from collections import Counter
from dataclasses import dataclass
from random import Random

from backend.security.verification.models import ClaimImportance, ClaimObservation, ClaimScope

from .claims import Claim, ClaimContent, ClaimKey, Criticality, Provenance, claim_digest, identifier
from .messages import DeliveredMessage, SemanticClass, Telemetry, parse_message
from .registry import ClaimRegistry, RegistryLimits

TIME_TOLERANCE = 1e-8
MAX_MESSAGE_AGE = 30.0
AUTH_INTERVAL = 5.0
AUTH_ISSUER_LIMIT = 2
AUTH_SOURCE_LIMIT = 1


@dataclass(frozen=True, slots=True)
class IssuerPolicy:
    issuer: str
    revision: str
    source_ids: tuple[str, ...]
    rsu: str
    road_id: str

    def __post_init__(self):
        for value in (self.issuer, self.revision, self.rsu, self.road_id):
            identifier(value)
        if (type(self.source_ids) is not tuple or not 1 <= len(self.source_ids) <= 12
                or len({identifier(value) for value in self.source_ids}) != len(self.source_ids)):
            raise ValueError("Expected bounded distinct authorized sources")


@dataclass(frozen=True, slots=True)
class ApplicationSettings:
    limits: RegistryLimits = RegistryLimits()
    issuer_policies: tuple[IssuerPolicy, ...] = ()

    def __post_init__(self):
        if (type(self.limits) is not RegistryLimits or type(self.issuer_policies) is not tuple
                or len(self.issuer_policies) > 8
                or any(type(policy) is not IssuerPolicy for policy in self.issuer_policies)
                or len({policy.issuer for policy in self.issuer_policies}) != len(self.issuer_policies)):
            raise ValueError("Invalid application message settings")


@dataclass(frozen=True, slots=True)
class IngressResult:
    status: str
    delivery: DeliveredMessage | None = None
    claim: Claim | None = None


@dataclass(frozen=True, slots=True)
class CriticalHandoff:
    authority: str
    observation: ClaimObservation


class ApplicationIngress:
    """Only the engine supplies actual packet sender, destination and receipt time."""

    def __init__(self, settings, seed, run_id):
        self.settings = settings
        self.run_id = run_id
        self.registry = ClaimRegistry(settings.limits)
        self.radio_rng = Random(f"m4-application:{seed}")
        self._active = {}
        self._last_episode = 0
        self._offer_tick = -1
        self._offers = 0
        self._auth_interval = -1
        self._issuer_usage = Counter()
        self._source_usage = Counter()
        self._policies = {policy.issuer: policy for policy in settings.issuer_policies}

    def sync_presence(self, ids, now):
        active = set(ids)
        for source in self._active.keys() - active:
            del self._active[source]
        for source in ids:
            if source not in self._active:
                self._last_episode += 1
                self._active[source] = (self._last_episode, now)
        self.registry.prune(active, now)

    def episode(self, source):
        presence = self.presence(source)
        return presence[0] if presence else None

    def presence(self, source):
        return self._active.get(source)

    def reserve_offer(self, tick):
        if tick != self._offer_tick:
            self._offer_tick, self._offers = tick, 0
        if self._offers >= self.settings.limits.offers_per_tick:
            return False
        self._offers += 1
        return True

    def _current(self, key):
        return key.run_id == self.run_id and key.episode == self.episode(key.source_id)

    def claim(self, key, now):
        item = self.registry.get(key, now) if self._current(key) else None
        return item.claim if item else None

    def claims_for_source(self, source, episode, now):
        if episode != self.episode(source):
            return ()
        return self.registry.by_source(self.run_id, source, episode, now)

    def receive_delivered(self, wire, *, sender, rsu, now, relayed):
        try:
            message = parse_message(wire)
        except (TypeError, ValueError):
            return IngressResult("invalid_payload")
        if message.run_id != self.run_id:
            return IngressResult("wrong_run")
        sender_episode = self.episode(sender)
        if sender_episode is None or (not relayed and sender != message.source_id):
            return IngressResult("identity_mismatch")
        presence = self._active.get(message.source_id)
        if presence is None or message.episode != presence[0]:
            return IngressResult("episode_mismatch")
        start = presence[1]
        if (not start - TIME_TOLERANCE <= message.created_at <= now + TIME_TOLERANCE
                or now - message.created_at > MAX_MESSAGE_AGE):
            return IngressResult("invalid_message_time")
        receipt = Provenance(sender, sender_episode, rsu, now)
        content = message.payload
        if isinstance(content, Telemetry) and content.sampled_at < start - TIME_TOLERANCE:
            return IngressResult("invalid_message_time")
        if not isinstance(content, ClaimContent):
            return (IngressResult("relay_rejected") if relayed
                    else IngressResult("accepted", DeliveredMessage(message, receipt)))
        if not start - TIME_TOLERANCE <= content.observed_at <= now + TIME_TOLERANCE or now >= content.expires_at:
            return IngressResult("invalid_claim_time")

        key = ClaimKey(message.run_id, message.source_id, message.episode, content.claim_id)
        item = self.registry.get(key, now)
        if relayed:
            if sender == message.source_id or item is None or item.message != message:
                return IngressResult("relay_rejected")
            self.registry.record_relay(key, receipt)
            return IngressResult("duplicate", DeliveredMessage(item.message, item.claim.provenance, receipt), item.claim)

        digest = claim_digest(key, message.semantic_class.value, content)
        claim = Claim(key, content, receipt, digest)
        status = self.registry.admit(claim, message, len(wire))
        if status == "accepted":
            return IngressResult(status, DeliveredMessage(message, receipt), claim)
        if status == "duplicate" and item is not None:
            return IngressResult(status, DeliveredMessage(item.message, item.claim.provenance), item.claim)
        return IngressResult(status)

    def grant_criticality(self, key, *, issuer, current_rsu, now, expires_at):
        """Called only by a configured trusted in-process authority."""
        item = self.registry.get(key, now) if self._current(key) else None
        policy = self._policies.get(issuer)
        if item is None or policy is None or item.claim.criticality is not None:
            return None
        claim = item.claim
        if (item.message.semantic_class is not SemanticClass.EMERGENCY or key.source_id not in policy.source_ids
                or current_rsu != policy.rsu or claim.provenance.ingress_rsu != policy.rsu
                or claim.content.scope.road_id != policy.road_id
                or type(expires_at) not in (int, float) or not now < expires_at <= claim.content.expires_at):
            return None
        interval = int(now / AUTH_INTERVAL)
        if interval != self._auth_interval:
            self._auth_interval = interval
            self._issuer_usage.clear()
            self._source_usage.clear()
        if self._issuer_usage[issuer] >= AUTH_ISSUER_LIMIT or self._source_usage[key.source_id] >= AUTH_SOURCE_LIMIT:
            return None
        grant = Criticality(issuer, policy.revision, key, claim.content.scope, policy.rsu, now, expires_at)
        self._issuer_usage[issuer] += 1
        self._source_usage[key.source_id] += 1
        return self.registry.attach_criticality(item, grant)

    def critical_handoff(self, key, *, current_rsu, now):
        claim = self.claim(key, now)
        grant = claim.criticality if claim else None
        if grant is None or current_rsu != grant.ingress_rsu or not grant.valid_from <= now < grant.expires_at:
            return None
        observation = ClaimObservation(key.run_id, key.source_id, key.episode, key.claim_id,
                                       ClaimImportance.CRITICAL, claim.content.observed_at, grant.expires_at,
                                       ClaimScope(rsu=grant.ingress_rsu))
        return CriticalHandoff(grant.issuer, observation)
