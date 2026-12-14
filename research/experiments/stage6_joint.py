"""Predeclared exploratory joint search over existing Stage 5 policy knobs."""
import argparse
from collections import Counter
from dataclasses import asdict
import gc
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import platform
from statistics import median, mean
from time import perf_counter_ns, process_time
import tracemalloc
from unittest.mock import patch

from backend.security.stage5.evidence import Settings
from backend.security.stage5.runtime import Stage5
from research.experiments.stage6_pilot import CandidateSim
from scripts.benchmark_stage5 import percentiles

SEEDS = (81, 82)
WORKLOADS = ("benign", "combined")
SETTINGS = {"reference": Settings()}
for i, (alpha, beta, (low, high)) in enumerate(product((0., .5), (0., 1.), ((3, 5), (5, 10))), 1):
    SETTINGS[f"joint-{i}"] = Settings(individual_alpha_gain=alpha, individual_beta_gain=beta,
                                     k_min=low, k_max=high)


def trial(seed, workload, settings):
    engine = CandidateSim(seed=seed, stage5_settings=settings)
    engine.set_config({"trust_mode": "adaptive", "rsu_backhaul_mbps": .25 if workload == "benign" else 2.})
    engine.rsu_tokens = {rsu["id"]: engine.config["rsu_backhaul_mbps"]*125000*.3 for rsu in engine.rsus}
    counts = Counter(dict(safety_offered=0, safety_delivered=0, legitimate_bytes=0,
                          attack_bytes=0, attack_delivered_bytes=0, protocol_bytes=0,
                          tp=0, fp=0, fn=0, tn=0, clean_mitigation_ticks=0, recovery_meter_ticks=0))
    tick_times, update_times, scoped_times, recovery = [], [], [], []
    first_meter = last_meter = None
    record, observe = engine._record_packet, Stage5.observe

    def track(src, dst, kind, size, delivered, *args):
        false_safety = kind == "SAFETY" and src == engine.attacker and engine.scenario == "combined"
        if kind == "SAFETY":
            counts["safety_offered"] += 1
            counts["safety_delivered"] += int(delivered)
        if kind == "APP_DATA":
            counts["protocol_bytes"] += size
        if kind == "UDP_FLOOD":
            counts["attack_bytes"] += size
            counts["attack_delivered_bytes"] += size*delivered
        elif not false_safety and kind != "APP_DATA":
            counts["legitimate_bytes"] += size*delivered
        return record(src, dst, kind, size, delivered, *args)

    def timed(observer, source, message, previous, result, sim):
        start, revision = perf_counter_ns(), observer.revision
        observe(observer, source, message, previous, result, sim)
        if observer.revision == revision:
            return
        computed = perf_counter_ns()
        row = sim.stage5_component_result(sim.vehicles[source].rsu, source)
        read = perf_counter_ns()
        assert row is not None and row.revision == observer.revision
        update_times.append(computed-start)
        scoped_times.append(read-start)
        assert 0 <= row.confidence <= row.effective/(row.effective+row.k)+1e-9
        if source == engine.attacker and engine.t > 20 and row.outcome == "RECOVERY":
            recovery.append((round(engine.t, 3), row.score))

    engine._record_packet = track
    t0 = process_time()
    with patch.object(Stage5, "observe", timed):
        for tick in range(450):
            if tick == 50 and workload == "combined":
                engine.set_scenario("combined")
            if tick == 200:
                engine.set_scenario("normal")
            start = perf_counter_ns()
            engine.step(.1)
            tick_times.append(perf_counter_ns()-start)
            for v in engine.vehicles.values():
                exposed = workload == "combined" and v.id == engine.attacker
                active = exposed and 50 <= tick < 200
                rate, state = engine._m3_policy(v)
                metered = rate is not None or v.m2_stage != "NORMAL"
                alert = metered or state == "SUSPICIOUS"
                counts["tp" if active and alert else "fn" if active else "fp" if alert else "tn"] += 1
                counts["clean_mitigation_ticks"] += int(metered and not exposed)
                if active and metered and first_meter is None:
                    first_meter = round(engine.t-5, 3)
                if exposed and tick >= 200 and metered:
                    counts["recovery_meter_ticks"] += 1
                    last_meter = tick
    subjects = engine.stage5.active.values()
    denial = 1-counts["attack_delivered_bytes"]/counts["attack_bytes"] if counts["attack_bytes"] else None
    release = None
    if workload == "combined" and last_meter != 449:
        release = 0. if last_meter is None else (last_meter-198)/10
    return dict(counts=counts, denial=denial, first_mitigation_seconds=first_meter, release_seconds=release,
                recovery_credits=recovery, support_at_end=sum(s.snapshot.behavior is not None for s in subjects),
                confidence_at_end=[round(s.routine.aged(engine.t)[0], 6) for s in subjects],
                cpu_seconds=round(process_time()-t0, 5), tick_latency_us=percentiles(tick_times),
                evidence_compute_us=percentiles(update_times), scoped_availability_us=percentiles(scoped_times))


def assessment(control, candidate):
    failures = set()
    differences = []
    for base, row in zip(control, candidate, strict=True):
        a, b = base["counts"], row["counts"]
        for metric, failure in (("safety_delivered", "SAFETY"), ("legitimate_bytes", "LEGITIMATE_BYTES")):
            if b[metric] < a[metric]:
                failures.add(failure)
        if a["safety_offered"] != b["safety_offered"]:
            failures.add("SAFETY")
        for metric, failure in (("clean_mitigation_ticks", "LEGITIMATE_MITIGATION"),
                                ("recovery_meter_ticks", "RECOVERY_MITIGATION"), ("protocol_bytes", "PROTOCOL_BYTES")):
            if b[metric] > a[metric]:
                failures.add(failure)
        if base["release_seconds"] is not None and (
                row["release_seconds"] is None or row["release_seconds"] > base["release_seconds"]):
            failures.add("RECOVERY_MITIGATION")
        if row["tick_latency_us"]["p99"] > 100000 or row["scoped_availability_us"]["p99"] > 1000:
            failures.add("LATENCY")
        if base["denial"] is not None:
            differences.append(row["denial"]-base["denial"])
            if b["tp"] < a["tp"] or (base["first_mitigation_seconds"] is not None and
                                    (row["first_mitigation_seconds"] is None or
                                     row["first_mitigation_seconds"] > base["first_mitigation_seconds"])):
                failures.add("DETECTION_OR_DELAY")
    ratio = median(b["cpu_seconds"]/a["cpu_seconds"] for a, b in zip(control, candidate, strict=True))
    if ratio > 1.25:
        failures.add("CPU")
    delta = mean(differences)
    if delta < .01-1e-12:
        failures.add("DENIAL_IMPROVEMENT")
    return dict(failures=sorted(failures), median_paired_cpu_ratio=ratio, mean_denial_delta=delta,
                denial_delta_range=[min(differences), max(differences)])


def run(path):
    if path.exists():
        raise FileExistsError("Choose a fresh result path")
    matrix = [(seed, workload) for seed in SEEDS for workload in WORKLOADS]
    cells = {name: [trial(seed, workload, settings) for seed, workload in matrix] for name, settings in SETTINGS.items()}
    outcomes = {name: assessment(cells["reference"], rows) for name, rows in cells.items() if name != "reference"}
    eligible = [name for name, value in outcomes.items() if not value["failures"]]
    selected = "reference"
    if eligible:
        best = max(outcomes[name]["mean_denial_delta"] for name in eligible)
        close = [name for name in eligible if best-outcomes[name]["mean_denial_delta"] <= .01]
        selected = min(close, key=lambda name: (bool(SETTINGS[name].individual_alpha_gain)
                                                + bool(SETTINGS[name].individual_beta_gain),
                                                outcomes[name]["median_paired_cpu_ratio"], name))
    gc.collect()
    tracemalloc.start()
    try:
        trial(SEEDS[0], "combined", SETTINGS["reference"])
        gc.collect()
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    report = dict(schema="marsnet.stage6.joint.exploration.v1", platform=platform.platform(),
                  python=platform.python_version(), source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  matrix=matrix, configurations={name: asdict(settings) for name, settings in SETTINGS.items()},
                  cells=cells, comparisons=outcomes, illustrative_selection=selected,
                  python_memory_sample=dict(seed=SEEDS[0], workload="combined", retained=retained, peak=peak),
                  fit_state="UNAVAILABLE_NO_INDEPENDENT_REGIONAL_PARAMETER_TARGETS", confirmation="NOT_RUN")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps(dict(selected=selected, comparisons=outcomes)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output)
