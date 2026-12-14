"""Extend three fixed exploratory cases through the recovery window."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import platform
from unittest.mock import patch

from research.experiments import stage6_causal as causal

ATTACK_END = 20.
STOP = 110


class RecoverySim(causal.CandidateSim):
    """Record the selected source's deliveries without altering packet policy."""
    def __init__(self, *args, **kwargs):
        self.source_delivery = Counter()
        super().__init__(*args, **kwargs)

    def _record_packet(self, src, dst, kind, size, delivered, reason, *args):
        if (src == self.attacker and kind in ("SAFETY", "TELEMETRY")
                and self.t > ATTACK_END + 1e-8):
            prefix = kind.lower()
            self.source_delivery[f"{prefix}_attempts"] += 1
            self.source_delivery[f"{prefix}_delivered"] += int(delivered)
            if not delivered:
                self.source_delivery[f"{prefix}_loss_{reason.lower()}"] += 1
        return super()._record_packet(src, dst, kind, size, delivered, reason, *args)


def release(changes, column, inactive):
    current = inactive
    first = None
    reactivations = []
    for change in changes:
        time, state = change[0], change[column]
        if time <= ATTACK_END:
            current = state
            continue
        if current != inactive and state == inactive and first is None:
            first = round(time-ATTACK_END, 3)
        if current == inactive and state != inactive:
            reactivations.append(round(time-ATTACK_END, 3))
        current = state
    return dict(first_release_after_cessation_s=first, reactivation_after_cessation_s=reactivations,
                active_at_end=current != inactive)


def trial(seed, configuration):
    instances = []

    def create(*args, **kwargs):
        sim = RecoverySim(*args, **kwargs)
        instances.append(sim)
        return sim

    with patch.object(causal, "CandidateSim", create):
        measurements = causal.physical(seed, configuration, "combined", STOP)
    policy = measurements["policy_changes"]
    return dict(seed=seed, configuration=configuration, m2=release(policy, 1, "NONE"),
                m3=release(policy, 2, None), subject_delivery=dict(instances[0].source_delivery),
                phase_traffic=measurements["traffic"], policy_changes=policy,
                subject_trace=measurements["trace"], cpu_seconds=measurements["cpu_seconds"],
                evidence_us=measurements["compute_us"], result_access_us=measurements["scoped_read_us"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Choose an unused output path")
    rows = [trial(seed, configuration) for seed in causal.SEEDS for configuration in causal.CANDIDATES]
    sha = lambda path: sha256(Path(path).read_bytes()).hexdigest()
    report = dict(schema="marsnet.stage6.recovery-exploration.v1", platform=platform.platform(),
                  python=platform.python_version(), sources={p.name: sha(p) for p in
                  (Path(__file__), Path(causal.__file__))}, previous_sha256=sha("docs/research/stage6-results/causal.json"),
                  attack_end_s=ATTACK_END, stop_s=STOP, held_out="NOT_RUN", runs=rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, separators=(",", ":"), sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(args.output)


if __name__ == "__main__":
    main()
