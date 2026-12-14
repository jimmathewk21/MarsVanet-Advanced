"""Isolated Stage 6 recovery-credit experiment. Serving trust remains untouched."""
import argparse
from collections import Counter
from dataclasses import dataclass
import gc
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import tracemalloc
from unittest.mock import patch

from backend.security.m3_adaptive_trust.reputation import AdaptiveTrust
from backend.security.stage5.evidence import Channel, Evidence, Observation, Settings, behavior
from backend.security.stage5.runtime import Stage5
from backend.storage.trust_profiles import FALLBACK
from research.experiments import stage6_thresholds as thresholds

OMISSIONS = ((15.5, 21.5), (44., 51.), (99., 109.))


@dataclass(slots=True)
class RecoveryWatch:
    episode_start: float | None = None
    last_invalid: float | None = None
    last_valid: float | None = None
    clean_since: float | None = None
    separated: bool = False
    recurrent: bool = False

    def missing(self):
        self.clean_since = self.last_valid = None

    def update(self, now, consistent, supported, settings):
        if self.last_invalid is not None and now-self.last_invalid > settings.long_seconds:
            self.recurrent = False
        if not consistent:
            if self.episode_start is None or self.separated:
                if (supported and self.episode_start is not None
                        and now-self.episode_start <= settings.long_seconds):
                    self.recurrent = True
                self.episode_start = now
            self.separated = False
            self.last_invalid = now
            self.missing()
            return False
        self.separated = True
        if self.last_valid is None or now-self.last_valid > settings.max_observation_age:
            self.clean_since = now
        self.last_valid = now
        return self.recurrent and now-self.clean_since < settings.short_seconds-1e-9


class StudiedTrust(AdaptiveTrust):
    def __init__(self, previous, subject, settings, metrics, enabled):
        super().__init__(**vars(previous))
        self.subject = subject
        self.settings = settings
        self.metrics = metrics
        self.enabled = enabled
        self.watch = RecoveryWatch()

    def observe(self, result, timestamp, now, profile, fallback, min_seconds, rate, confidence_gain):
        moments = self.subject.routine.long
        supported = (moments.eligible >= self.settings.minimum_support
                     and moments.eligible >= moments.observed*self.settings.coverage_min)
        before = self.watch.recurrent
        wait = self.watch.update(now, result.consistent, supported, self.settings)
        self.metrics["new_recurrence_flags"] += int(self.watch.recurrent and not before)
        self.metrics["valid_observations_in_hold"] += int(wait)
        if self.enabled and wait:
            self.metrics["gated_valid_observations"] += 1
            start = self.streak_started if self.streak_started is not None else now
            min_seconds = max(min_seconds, now-start+1.)
        return super().observe(result, timestamp, now, profile, fallback, min_seconds, rate, confidence_gain)


def study_case(seed, sparse, gate):
    metrics = Counter()
    original = Stage5.observe
    original_engine = thresholds.CandidateSim

    class FixtureEngine(original_engine):
        def _send_safety(self, vehicle, is_misinfo, timestamp=None):
            if sparse and vehicle.id == self.attacker and thresholds.inside(round(self.t, 6), OMISSIONS):
                metrics["scheduled_omissions"] += 1
                return
            return super()._send_safety(vehicle, is_misinfo, timestamp)

    def inspect(stage, source, message, previous, result, sim):
        subject = stage.active.get(source)
        if subject is not None:
            if not isinstance(subject.trust, StudiedTrust):
                subject.trust = StudiedTrust(subject.trust, subject, stage.settings, metrics, gate)
            stamp = subject.routine.stamp
        original(stage, source, message, previous, result, sim)
        if (subject is not None and subject.routine.stamp != stamp
                and subject.snapshot.outcome == "INELIGIBLE_ANCHOR_OR_CHECK"):
            subject.trust.watch.missing()

    with (patch.object(thresholds, "CandidateSim", FixtureEngine),
          patch.object(Stage5, "observe", inspect)):
        result = thresholds.trial("intermittent", seed, "reference")
    return dict(result, sparse=sparse, gate_enabled=gate, recovery_watch=dict(metrics))


def probe():
    """Direct test of the two recurrence meanings, with no network traffic."""
    settings = Settings()
    result = {}
    for name, flags in {
        "sustained_valid": (True,)*10,
        "adjacent_invalid": (True,)*4+(False, False)+(True,)*4,
        "intermittent_invalid": (True,)*4+(False, True, False)+(True,)*3,
        "too_little_support": (False, True, False),
    }.items():
        routine = Evidence(settings)
        subject = SimpleNamespace(routine=routine)
        stats_count = Counter()
        trust = StudiedTrust(AdaptiveTrust(.75, .75), subject, settings, stats_count, True)
        comparison = []
        for stamp, valid in enumerate(flags, 1):
            reason = "Message consistent" if valid else "Implausible acceleration"
            check = SimpleNamespace(consistent=valid, severity=0. if valid else .7, reason=reason)
            sample = Observation(stamp, stamp, valid, check.severity, 1., Channel.ROUTINE, "offline_probe")
            routine.observe(sample, settings)
            trust.observe(check, stamp, stamp, FALLBACK, None, 2., .025, 0.)
            long, _ = routine.statistics(stamp, settings)
            comparison.append(dict(time=stamp, recurrence=long.recurrence, signed=behavior(long, settings),
                                   watch=trust.watch.recurrent, score=trust.score))
        result[name] = dict(samples=comparison, watch_metrics=dict(stats_count))
    return result


def run():
    base = Path("docs/research/stage6-results/thresholds.json")
    source = json.loads(base.read_bytes())
    comparisons = [row for row in source["runs"] if row["scenario"] == "intermittent" and row["mode"] == "reference"]
    assert {row["seed"] for row in comparisons} == set(thresholds.SEEDS)
    rows = [study_case(seed, sparse, gate) for seed in thresholds.SEEDS
            for sparse, gate in ((False, True), (True, False), (True, True))]
    gc.collect()
    tracemalloc.start()
    try:
        probe()
        gc.collect()
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return dict(schema="marsnet.stage6.recurrence-exploration.v1", held_out="NOT_RUN", omissions=OMISSIONS,
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                threshold_source_sha256=sha256(Path(thresholds.__file__).read_bytes()).hexdigest(),
                archived_sha256=sha256(base.read_bytes()).hexdigest(), archived_reference=comparisons,
                runs=rows, probes=probe(), traced_probe=dict(peak_bytes=peak, retained_bytes=retained))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Select an unused experiment output path")
    report = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, separators=(",", ":"), sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(args.output)
