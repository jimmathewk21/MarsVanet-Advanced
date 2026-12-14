"""Fixed Stage 6 threshold scenarios. The application never imports this driver."""
import argparse
from collections import Counter
import gc
from hashlib import sha256
import json
from pathlib import Path
import platform
from random import Random
from time import perf_counter_ns, process_time
import tracemalloc
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.security.stage5.runtime import Stage5
from research.experiments.stage6_causal import SEEDS
from research.experiments.stage6_joint import SETTINGS
from research.experiments.stage6_pilot import CandidateSim
from scripts.benchmark_stage5 import percentiles

SCENARIOS = {
    "mild_recurrence": (7., ((10, 12), (24, 26), (95, 97), (143, 145))),
    "intermittent": (12., ((10, 14), (18, 22), (90, 94), (125, 129))),
}
TRANSFERS = ((50, 70), (154, 174))
MODES = ("legacy", "adaptive", "reference", "joint-8")
END = 220


def inside(now, spans):
    return any(start <= now < end for start, end in spans)


def expected_offset(scenario, now):
    offset, spans = SCENARIOS[scenario]
    return offset if inside(now, spans) else 0.


def trial(scenario, seed, mode):
    engine = (CandidateSim if mode in SETTINGS else SimEngine)(seed=seed, stage5_settings=SETTINGS.get(mode))
    engine.set_config({"trust_mode": "legacy" if mode == "legacy" else "adaptive"})
    actor = engine.attacker
    rng = Random(seed+9000)
    counts, tiers, checker = Counter(), Counter(), Counter()
    seconds, states, update_us, scoped_us = [], [], [], []
    receive, record, observe = engine.receive_safety_message, engine._record_packet, Stage5.observe
    in_transfer = False
    previous_state = None

    def track(src, dst, kind, size, delivered, reason, *args):
        false_report = kind == "SAFETY" and src == actor and expected_offset(scenario, round(engine.t, 6)) > 1.
        if kind == "SAFETY":
            key = "false_report" if false_report else "faithful_safety"
            counts[f"{key}_offered"] += 1
            counts[f"{key}_delivered"] += int(delivered)
        elif kind == "UDP_FLOOD":
            counts["attack_bytes_offered"] += size
            counts["attack_bytes_delivered"] += size*delivered
        elif kind == "TELEMETRY":
            counts["legitimate_bytes_offered"] += size
            counts["legitimate_bytes_delivered"] += size*delivered
            if in_transfer:
                counts["transfer_delivered"] += int(delivered)
                if not delivered:
                    counts[f"transfer_loss:{reason}"] += 1
        elif kind == "APP_DATA":
            counts["application_bytes_offered"] += size
        return record(src, dst, kind, size, delivered, reason, *args)

    def delivered_report(source, payload):
        if source != actor:
            return receive(source, payload)
        offset = expected_offset(scenario, round(engine.t, 6))
        if offset:
            body = json.loads(payload)
            body["speed"] += offset
            payload = json.dumps(body).encode()
        outcome = receive(source, payload)
        label = "false" if abs(offset) > 1. else "faithful"
        checker[(label, outcome.reason if outcome else "unscored")] += 1
        return outcome

    def publication(owner, source, message, previous, result, sim):
        start, revision = perf_counter_ns(), owner.revision
        observe(owner, source, message, previous, result, sim)
        if revision == owner.revision:
            return
        ready = perf_counter_ns()
        snapshot = sim.stage5_component_result(sim.vehicles[source].rsu, source)
        received = perf_counter_ns()
        assert snapshot is not None and snapshot.revision == owner.revision
        assert 0. <= snapshot.confidence <= snapshot.effective/(snapshot.effective+snapshot.k)+1e-9
        update_us.append(ready-start)
        scoped_us.append(received-start)

    engine._record_packet = track
    engine.receive_safety_message = delivered_report
    start_cpu = process_time()
    with patch.object(Stage5, "observe", publication):
        for tick in range(END*10):
            if scenario == "intermittent" and tick in (1250, 1290):
                engine.set_scenario("flood" if tick == 1250 else "normal")
            engine.step(.1)
            now = round(engine.t, 6)
            v = engine.vehicles[actor]
            rate, label = engine._m3_policy(v)
            m2 = ("DROP" if engine.t < v.blocked_until else
                  "METER" if v.m2_stage == "METER" and engine.t < v.meter_expires else "NONE")
            state = (rate, label, m2)
            if state != previous_state:
                states.append([now, *state])
                previous_state = state
            expected = "false" if expected_offset(scenario, now) else "faithful"
            tiers[f"{expected}:{rate if rate is not None else 'open'}"] += 1
            if expected == "faithful" and rate is not None:
                counts["actor_faithful_restricted_ticks"] += 1
            if expected == "false" and rate is not None:
                counts["actor_false_restricted_ticks"] += 1
            for other in engine.vehicles.values():
                if other.id != actor and other.mobility_active and engine._m3_policy(other)[0] is not None:
                    counts["other_restricted_vehicle_ticks"] += 1
            if inside(now, TRANSFERS):
                offers = 1 + tick % 2
                counts["transfer_planned"] += offers
                if v.rsu is None:
                    counts["transfer_outside_association"] += offers
                else:
                    in_transfer = True
                    for _ in range(offers):
                        engine._send(actor, v.rsu, "TELEMETRY", 1250, radio_rng=rng)
                    in_transfer = False
            if (tick + 1) % 10 == 0:
                subject = engine.stage5.active.get(actor) if engine.stage5 else None
                trust = subject.trust if subject else v.adaptive_trust
                row = subject.snapshot if subject else None
                aged_confidence, aged_effective = subject.routine.aged(now) if subject else (None, None)
                seconds.append([now, expected, rate, m2, trust.score if trust else v.reputation,
                                aged_confidence if row else trust.confidence if trust else None,
                                aged_effective, row.k if row else None, v.rsu])
    release = []
    for start, end in SCENARIOS[scenario][1]:
        next_start = next((a for a, _ in SCENARIOS[scenario][1] if a > end), END)
        at_end = [r for r in states if r[0] < end][-1][1]
        tail = [r for r in states if end <= r[0] < next_start and r[1] is None]
        release.append(dict(start=start, end=end, restricted_at_end=at_end is not None,
                            release_seconds=round(tail[0][0]-end, 3) if at_end is not None and tail else None,
                            censored=at_end is not None and not tail))
    return dict(scenario=scenario, seed=seed, mode=mode, counts=counts, tier_ticks=tiers,
                reports={f"{label}:{reason}": count for (label, reason), count in checker.items()},
                state_changes=states, second_samples=seconds, recovery_windows=release,
                cpu_seconds=round(process_time()-start_cpu, 5), evidence_us=percentiles(update_us),
                scoped_availability_us=percentiles(scoped_us))


def run():
    rows = [trial(scenario, seed, mode) for scenario in SCENARIOS for seed in SEEDS for mode in MODES]
    gc.collect()
    tracemalloc.start()
    try:
        trial("mild_recurrence", SEEDS[0], "reference")
        gc.collect()
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return dict(schema="marsnet.stage6.threshold-exploration.v1", platform=platform.platform(),
                python=platform.python_version(), held_out="NOT_RUN",
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                recovery_record_sha256=sha256(Path("docs/research/stage6-results/recovery.json").read_bytes()).hexdigest(),
                scenarios=SCENARIOS, transfers=TRANSFERS,
                sample_columns=["time", "expected", "m3_kbps", "m2_gate", "score", "confidence",
                                "effective", "k", "association"],
                runs=rows, traced_reference=dict(peak_bytes=peak, retained_bytes=retained))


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
