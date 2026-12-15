"""Opt-in simulator adapter for authorized intelligence readers."""

from backend.security.enforcement import ObservationRef
from backend.security.intelligence import IntelligenceKey, IntelligencePublisher, Summary

SERVING_TTL = 2.0
CANDIDATE_TTL = 2.0
ADVISORY_TTL = 5.0


def open_rsu_publisher(engine, rsu, reader, keys, *, expires_at):
    """Bind an explicit controller grant to current association and run state.

    This factory is for trusted components. It is not a request handler.
    """
    if type(keys) is not tuple or len(keys) > 160 or any(type(key) is not IntelligenceKey for key in keys):
        raise ValueError("Expected a bounded list of intelligence keys")
    with engine.lock:
        if rsu not in {entry["id"] for entry in engine.rsus}:
            raise ValueError("Unknown serving RSU")
        generation = engine.traffic_generation
        associations = {}
        for key in keys:
            if key.kind == "regional":
                # Regional access is an explicit controller grant. It does not
                # follow from association or imply an available regional result.
                continue
            if type(key.subject) is not str:
                raise ValueError("Expected a modeled subject")
            vehicle = engine.vehicles.get(key.subject)
            if vehicle is None or not vehicle.mobility_active or vehicle.rsu != rsu:
                raise ValueError("Subject is outside the serving scope")
            associations[key.subject] = vehicle.association_epoch

    def visible(key):
        with engine.lock:
            if engine.traffic_generation != generation:
                return False
            if key.kind == "regional":
                return True
            vehicle = engine.vehicles.get(key.subject)
            return (vehicle is not None and vehicle.mobility_active and vehicle.rsu == rsu
                    and vehicle.association_epoch == associations[key.subject])

    def capture(key, now):
        with engine.lock:
            if not visible(key) or engine.t != now:
                return None
            return _capture(engine, key, rsu, now)

    return IntelligencePublisher("sim-controller", rsu, generation, reader, keys,
                                 expires_at, lambda: engine.t, visible, capture)


def serving_values(engine, subject, rsu, now):
    """Project the current serving summary under the engine lock."""
    vehicle = engine.vehicles[subject]
    config = engine.config
    mode = config.get("trust_mode", "legacy")
    score = confidence = rate = None
    if config["m3_enabled"]:
        rate, _ = engine._m3_policy(vehicle)
        trust = vehicle.adaptive_trust
        if mode == "legacy":
            score = vehicle.reputation
        elif trust is not None:
            score, confidence = trust.score, trust.confidence
    m2, deadline = "DISABLED", None
    if config["m2_enabled"] and config["m2_monitored_rsu"] in ("*", rsu):
        m2 = "NORMAL"
        if now < vehicle.blocked_until:
            m2, deadline = "BLOCK", vehicle.blocked_until
        elif vehicle.m2_stage == "METER" and now < vehicle.meter_expires:
            m2, deadline = "METER", vehicle.meter_expires
    return mode, score, confidence, m2, deadline, rate


def _capture(engine, key, rsu, now):
    generation = engine.traffic_generation
    subject, kind = key.subject, key.kind
    if kind == "serving":
        values = serving_values(engine, subject, rsu, now)
        deadline = values[4]
        expiry = min(now + SERVING_TTL, deadline) if deadline is not None else now + SERVING_TTL
        return Summary(ObservationRef("sim-policy", generation, engine.tick_index, now), expiry, values)
    if kind == "candidate":
        candidate = engine.stage5_component_result(rsu, subject)
        if candidate is not None:
            return Summary(ObservationRef("stage5-candidate", candidate.run, candidate.revision, candidate.updated_at),
                           candidate.updated_at + CANDIDATE_TTL,
                           (candidate.score, candidate.confidence, candidate.outcome))
    elif kind == "traffic":
        evidence = engine.latest_traffic_evidence(subject)
        if evidence is not None:
            return Summary(ObservationRef("stage2-medium", generation,
                                          int(evidence.evidence_id.rsplit("-", 1)[1]), evidence.time),
                           evidence.window_end + evidence.window_seconds,
                           (evidence.m2_state, evidence.quality.coverage,
                            evidence.quality.observation, evidence.quality.valid))
    elif kind == "regional" and engine.stage5 is not None:
        region = engine.stage5.regions.published(subject)
        if region is not None:
            return Summary(ObservationRef("stage5-region", generation, region.revision, region.observed_at),
                           region.observed_at + 2 * engine.stage5_settings.region_interval,
                           (region.rate_per_1000_hours, region.alpha, region.status))
    elif kind == "m4" and engine.live_verification is not None:
        episode = engine.application_ingress.episode(subject)
        for outcome in reversed(engine.live_verification.recent_outcomes()):
            claim = outcome.session.claim_key
            if claim.source_id == subject and claim.episode == episode and claim.run_id == generation:
                return Summary(ObservationRef("stage4-verdict", generation, outcome.session.candidate_id,
                                              outcome.completed_at), outcome.completed_at + ADVISORY_TTL,
                               (outcome.disposition,))
    return None
