"""Small offline comparisons of Stage 5 alternatives on an unlabeled routine trace."""
from dataclasses import replace
import json
from statistics import mean
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.security.stage5.evidence import Evidence, Settings, behavior, number
from backend.storage.trust_profiles import FALLBACK


def trace(seed, scenario, ticks):
    settings = Settings()
    sim = SimEngine(seed=seed, stage5_settings=settings)
    sim.set_scenario(scenario)
    chosen = sim.stage5.active[sim.attacker].routine
    observations = []
    original = Evidence.observe

    def record(accumulator, observation, configuration):
        accepted = original(accumulator, observation, configuration)
        if accepted and accumulator is chosen:
            observations.append(observation)
        return accepted

    with patch.object(Evidence, "observe", record):
        for _ in range(ticks):
            sim.step(.1)
    return sim, observations


def confidence_variants(observations, settings, mode):
    evidence = Evidence(settings)
    credit = 0.
    result = None
    for sample in observations:
        if not evidence.observe(sample, settings):
            continue
        long, short = evidence.statistics(sample.received, settings)
        stable = long.stability if long.stability is not None else None
        k = FALLBACK.k if stable is None else round(settings.k_min+(settings.k_max-settings.k_min)*(1-stable))
        if mode in ("half_life_only", "frozen_k"):
            k = FALLBACK.k
        if mode == "k_only":
            short = replace(short, stability=None)
        if mode == "shared_stability":
            short = replace(short, stability=stable)
        if mode == "quality_reused" and sample.quality is not None and long.coverage is not None:
            sample = replace(sample, quality=sample.quality*long.coverage)
        prev = evidence.last_credit
        evidence.update_confidence(sample, settings, k, short)
        if evidence.last_credit != prev:
            credit += sample.quality
        effective = evidence.effective
        confidence = (effective/(effective+k) if mode == "unrestricted" else
                      min(effective/(effective+k), settings.confidence_gain*credit) if mode == "evidence_gated" else
                      evidence.confidence)
        result = dict(k=k, half_life=evidence.half_life, confidence=confidence, support=long.support)
    return result


def evaluate(seed=14, scenario="combined", ticks=300, *, channel_weights=None):
    if not 10 <= ticks <= 600:
        raise ValueError("Use 10–600 ticks")
    sim, observations = trace(seed, scenario, ticks)
    stage = sim.stage5
    settings = stage.settings
    subject = stage.active[sim.attacker]
    long, _ = subject.routine.statistics(sim.t, settings)
    seen = stage.identity.addresses.get(sim.attacker)
    routine = subject.routine.count
    targeted, audit = (sum(outcomes.values()) for outcomes in stage.channel_outcomes.values())
    weighted = None
    if channel_weights is not None:
        if (len(channel_weights) != 3 or not all(number(value, 0, 1) for value in channel_weights)
                or abs(sum(channel_weights)-1) > 1e-9):
            raise ValueError("Expected three nonnegative channel weights summing to one")
        weighted = sum(weight*count for weight, count in zip(channel_weights, (routine, targeted, audit)))
    regional = [cell.published for cell in stage.regions.cells.values() if cell.published is not None]
    available = [row.rate_per_1000_hours for row in regional if row.rate_per_1000_hours is not None]
    variants = {mode: confidence_variants(observations, settings, mode) for mode in (
        "k_only", "half_life_only", "shared_stability", "separated", "quality_reused",
        "unrestricted", "evidence_gated", "frozen_k")}
    return dict(seed=seed, scenario=scenario, ticks=ticks, observations=len(observations),
                alpha=dict(constant=FALLBACK.alpha, regional_only=None, gated=subject.snapshot.alpha,
                           reason="NO_INDEPENDENT_FIT"),
                quality=dict(separated=variants["separated"], reused=variants["quality_reused"]),
                stability={name: variants[name] for name in ("k_only", "half_life_only", "shared_stability", "separated")},
                incidents=dict(admitted=len(stage.regions.seen), unweighted_rate=None,
                               weighted_exposure_mean_rate=mean(available) if available else None,
                               reason="NO_INDEPENDENT_ADJUDICATION_IN_TRACE"),
                confidence={name: variants[name] for name in ("unrestricted", "evidence_gated", "frozen_k", "separated")},
                channels=dict(pooled=routine+targeted+audit, routine=routine, separated=(routine, targeted, audit),
                              weighted=weighted, reason="NO_APPROVED_SELECTION_WEIGHTS" if weighted is None else None),
                identity=dict(address_only=seen.score if seen else None, provisional=subject.snapshot.initial_score,
                              continuity_only=None, hybrid=subject.snapshot.identity,
                              reason="NO_DEPARTURE_OR_ADDRESS_CHANGE_IN_TRACE"),
                behavior={name: behavior(long, settings, method=name)
                          for name in ("severity_only", "valid_invalid", "combined", "protected")})


if __name__ == "__main__":
    for workload in ("normal", "combined"):
        print(json.dumps(evaluate(scenario=workload), allow_nan=False))
