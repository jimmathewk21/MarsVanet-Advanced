"""Opt-in, in-process candidate trust for the local simulator."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from threading import BoundedSemaphore

from backend.security.doubt.observer import ABSOLUTE_VIOLATION, REPORT_CLOCK_TOLERANCE, TEMPORAL_VIOLATIONS
from backend.security.m1_static.rules import NODE_IPS
from backend.security.m3_adaptive_trust.reputation import AdaptiveTrust, DEFAULT_RECOVERY_RATE, DEFAULT_RECOVERY_SECONDS
from backend.storage.trust_profiles import FALLBACK

from .evidence import Channel, Evidence, Observation, behavior, clip
from .identity import Identity, IdentityHistory, MAX_IDENTITIES, Pose
from .region import Regions

SCHEMA = "marsnet.stage5.candidate.v1"
_MODEL_WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="marsnet-stage5-model")
_MODEL_SLOTS = BoundedSemaphore(2)


@dataclass(frozen=True, slots=True)
class Candidate:
    run: int
    revision: int
    episode: int
    updated_at: float
    region: str | None
    score: float
    initial_score: float
    confidence: float
    effective: float
    half_life: float
    alpha: float
    beta: float
    k: int
    behavior: float | None
    coverage: float | None
    stability_long: float | None
    stability_short: float | None
    identity: str
    alpha_source: str
    beta_source: str
    k_source: str
    behavioral_source: str | None
    outcome: str


class Subject:
    def __init__(self, episode, now, settings, prior, restored, identity):
        score, confidence, effective, stamp = restored or (prior, 0., 0., -1.)
        self.episode = episode
        self.entered = now
        self.identity = identity
        self.trust = AdaptiveTrust(score, score, confidence, latest_timestamp=stamp)
        self.routine = Evidence(settings, now=now, confidence=confidence, effective=effective)
        self.routine.stamp = stamp
        self.anchor = None
        self.region = None
        self.pending_zone = None
        self.pending_since = now
        self.pose = None
        self.rsu = None
        self.snapshot = None
        self.doubt = None
        self.beta_correction = None


class Stage5:
    """The simulator owns synchronization. Published records are immutable."""
    def __init__(self, run, settings, *, authorities=(), forest=None):
        self.run = run
        self.settings = settings
        self.authorities = authorities
        self.forest = forest
        self.identity = IdentityHistory(settings.identity_ttl)
        self.regions = Regions(settings, authorities, forest)
        self.active = {}
        self.revision = self.episode = self.beta_inferences = 0
        self.next_refresh = 0.
        self.pending_inference = None
        self.skipped_inference = 0
        self.channel_outcomes = {channel: Counter() for channel in (Channel.TARGETED, Channel.AUDIT)}
        self.retained_outcomes = set()
        self.last_channel = {}

    def presence(self, sim, elapsed):
        now = sim.t
        present = {v.id: v for v in sim.vehicles.values() if v.mobility_active}
        for identity in self.active.keys()-present.keys():
            subject = self.active.pop(identity)
            routine = subject.routine
            confidence, effective = routine.aged(now)
            address = NODE_IPS.get(identity, identity)
            self.identity.remember(identity, Identity(now, address, subject.pose, subject.trust.score,
                                                      confidence, effective, routine.half_life, routine.stamp))
            self.identity.published.pop(address, None)
        counts = Counter()
        for identity, v in present.items():
            pose = Pose(v.x, v.y, v.speed/3.6, v.angle)
            profile, _ = sim.trust_catalog.lookup(v.x, v.y)
            region = profile.zone if v.rsu and profile.zone != "fallback" else None
            subject = self.active.get(identity)
            if subject is None:
                if len(self.active) >= MAX_IDENTITIES:
                    continue
                address = NODE_IPS.get(identity, identity)
                restored, provenance = self.identity.restore(
                    identity, address, pose, now, sim.config["max_acceleration_mps2"],
                    sim.config["position_tolerance_m"],
                )
                self.episode += 1
                # A modeled zone may seed the initial prior only. It supplies no confidence.
                subject = self.active[identity] = Subject(self.episode, now, self.settings, profile.prior,
                                                          restored, provenance)
                self.identity.published[address] = identity
                self.publish(subject, now, FALLBACK.alpha, FALLBACK.beta, FALLBACK.k, None, None, None,
                             "STATIC_FALLBACK", "STATIC_FALLBACK", "STATIC_FALLBACK", "AWAITING_EVIDENCE")
            if subject.pending_zone != region:
                subject.pending_zone, subject.pending_since = region, now
                subject.beta_correction = None
            if region is not None and now-subject.pending_since >= self.settings.region_dwell-1e-9:
                subject.region = region
            elif not v.rsu:
                subject.region = None
            if region is not None:
                counts[region] += 1
            subject.pose, subject.rsu = pose, v.rsu
        self.regions.accrue(counts, now, elapsed)

    def prepare(self, now):
        if now < self.next_refresh-1e-9:
            return
        self.next_refresh = now+self.settings.region_interval
        self.regions.publish(now)
        if self.forest is None:
            return
        jobs = []
        for region, cell in self.regions.cells.items():
            row = cell.published
            if row is not None and row.status == "PENDING_MODEL":
                jobs.append(("alpha", region, row.revision, (row.rate_per_1000_hours, row.exposure_hours)))
        for source, s in self.active.items():
            s.beta_correction = None
            long, _ = s.routine.statistics(now, self.settings)
            if (self.forest.has("beta") and s.rsu is not None and s.region == s.pending_zone
                    and now-s.pending_since >= self.settings.region_dwell-1e-9 and long.stability is not None
                    and long.coverage is not None and long.coverage >= self.settings.coverage_min):
                jobs.append(("beta", source, (self.regions.revision, s.episode, s.region),
                             (long.stability, long.coverage, long.valid)))
        return tuple(jobs)

    def infer(self, jobs):
        return tuple((kind, key, revision, self.forest.predict(kind, values)) for kind, key, revision, values in jobs)

    def advance_models(self, now):
        ready = self.pending_inference
        if ready is not None and ready.done():
            self.pending_inference = None
            try:
                predictions = ready.result()
            except Exception:
                # A forecast error degrades this optional publication only.
                self.skipped_inference += 1
            else:
                self.apply(predictions)
        jobs = self.prepare(now)
        if jobs:
            if self.pending_inference is not None or not _MODEL_SLOTS.acquire(blocking=False):
                self.skipped_inference += 1
                return
            try:
                self.pending_inference = _MODEL_WORKER.submit(self.infer, jobs)
            except RuntimeError:
                _MODEL_SLOTS.release()
                self.skipped_inference += 1
            else:
                self.pending_inference.add_done_callback(lambda _: _MODEL_SLOTS.release())

    def apply(self, predictions):
        for kind, key, revision, prediction in predictions:
            if kind == "alpha":
                self.regions.apply(key, revision, prediction)
                continue
            subject = self.active.get(key)
            if subject is not None and (self.regions.revision, subject.episode, subject.pending_zone) == revision:
                self.beta_inferences += 1
                if prediction is not None:
                    limit = self.settings.beta_correction_limit
                    subject.beta_correction = clip(prediction, -limit, limit)

    def ingest_doubt(self, result, expires):
        s = self.active.get(result.vehicle_id)
        if s is not None and result.region == s.region and result.m2.usable and result.m3.usable:
            s.doubt = (result.region, expires)

    def reset_checks(self, now, *, clear_evidence=False):
        for s in self.active.values():
            s.anchor = None
            s.trust.clear_streak()
            s.doubt = None
            s.beta_correction = None
            if clear_evidence:
                stamp = s.routine.stamp
                s.routine = Evidence(self.settings, now=now)
                s.routine.stamp = stamp
                s.trust.confidence = 0.
                self.publish(s, now, FALLBACK.alpha, FALLBACK.beta, FALLBACK.k, None, None, None,
                             "STATIC_FALLBACK", "STATIC_FALLBACK", "STATIC_FALLBACK", "PHYSICAL_CONFIGURATION_CHANGED")

    def observe(self, source, message, previous, result, sim):
        s = self.active.get(source)
        now, stamp = sim.t, message.timestamp
        limit = self.settings.max_observation_age
        if (s is None or s.rsu is None or stamp < s.entered-REPORT_CLOCK_TOLERANCE or stamp <= s.routine.stamp
                or not 0 <= stamp <= now+REPORT_CLOCK_TOLERANCE or now-stamp > limit):
            return
        comparable = previous is not None and previous.timestamp == s.anchor and 0 < stamp-s.anchor <= limit
        qualified = (result.reason == ABSOLUTE_VIOLATION
                     or comparable and (result.consistent or result.reason in TEMPORAL_VIOLATIONS))
        if result.consistent:
            s.anchor = stamp
        sample = Observation(stamp, now, result.consistent, result.severity, 1. if qualified else None,
                             Channel.ROUTINE, "DELIVERED_M3_PHYSICAL_CHECK")
        if not s.routine.observe(sample, self.settings):
            return
        long, short = s.routine.statistics(now, self.settings)
        supported = long.coverage is not None and long.coverage >= self.settings.coverage_min
        k = FALLBACK.k
        k_source = "STATIC_FALLBACK"
        if supported and long.stability is not None:
            k = round(self.settings.k_min+(self.settings.k_max-self.settings.k_min)*(1-long.stability))
            k_source = "PROVISIONAL_LONG_STABILITY"
        raw_behavior = behavior(long, self.settings)
        regional = self.regions.published(s.region)
        eligible_region = (s.region is not None and s.region == s.pending_zone and s.doubt is not None
                           and s.doubt[0] == s.region and now <= s.doubt[1]
                           and now-s.pending_since >= self.settings.region_dwell-1e-9)
        alpha, alpha_source = FALLBACK.alpha, "STATIC_FALLBACK"
        if eligible_region and regional is not None and regional.alpha is not None:
            alpha, alpha_source = regional.alpha, "REGIONAL_RF"
        confidence, _ = s.routine.aged(now)
        if raw_behavior is not None and confidence > 0:
            alpha = clip(alpha*(1+self.settings.individual_alpha_gain*confidence*raw_behavior), .01, .33)
            alpha_source += "+ROUTINE_BEHAVIOR"
        beta, beta_source = FALLBACK.beta, "STATIC_FALLBACK_ROR_UNAVAILABLE"
        if supported and long.valid is not None:
            # This deterministic individual candidate is provisional, with no regional Beta adjustment.
            beta = FALLBACK.beta*(1+self.settings.individual_beta_gain*long.valid)
            beta_source = "PROVISIONAL_ROUTINE_VALID_RATIO_ROR_UNAVAILABLE"
        if supported and s.beta_correction is not None:
            beta = clip(beta+s.beta_correction, .02, .25)
            beta_source += "+CACHED_RF_CORRECTION"
        s.routine.update_confidence(sample, self.settings, k, short)
        s.trust.confidence = s.routine.confidence
        outcome = "INELIGIBLE_ANCHOR_OR_CHECK"
        if qualified:
            profile = replace(FALLBACK, alpha=alpha, beta=beta, k=k)
            decision = s.trust.observe(result, stamp, now, profile, None,
                                       sim.config.get("trust_recovery_seconds", DEFAULT_RECOVERY_SECONDS),
                                       sim.config.get("trust_recovery_rate", DEFAULT_RECOVERY_RATE), 0.)
            outcome = ("INVALID" if not result.consistent else
                       "RECOVERY" if decision["delta"] > 0 else "VALID_WAITING_FOR_RECOVERY")
        else:
            s.trust.clear_streak()
        self.publish(s, now, alpha, beta, k, raw_behavior, long, short, alpha_source, beta_source, k_source, outcome)

    def publish(self, subject, now, alpha, beta, k, score, long, short, alpha_source, beta_source, k_source, outcome):
        self.revision += 1
        subject.snapshot = Candidate(
            self.run, self.revision, subject.episode, now, subject.region, subject.trust.score,
            subject.trust.initial_prior, subject.routine.confidence, subject.routine.effective,
            subject.routine.half_life, alpha, beta, k, score, long.coverage if long else None,
            long.stability if long else None, short.stability if short else None, subject.identity, alpha_source,
            beta_source, k_source, subject.routine.provenance, outcome,
        )

    def component_result(self, requester_rsu, source):
        s = self.active.get(source)
        return s.snapshot if s is not None and requester_rsu is not None and s.rsu == requester_rsu else None

    def collect_outcomes(self, outcomes):
        for outcome in outcomes:
            # Cumulative disposition counts are independent of identity and never enter routine evidence.
            if outcome.session.session_id in self.retained_outcomes:
                continue
            route = outcome.session.route.value
            channel = Channel.AUDIT if route == "low_doubt_audit" else Channel.TARGETED
            self.channel_outcomes[channel][outcome.disposition] += 1
            self.last_channel[channel] = (route, outcome.completed_at)
        self.retained_outcomes = {outcome.session.session_id for outcome in outcomes}
