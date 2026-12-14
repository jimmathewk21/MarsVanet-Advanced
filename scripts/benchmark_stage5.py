"""Bounded paired Stage 5 simulator probe with offline workload labels."""
import argparse
from collections import Counter
from functools import wraps
import gc
import json
import platform
from statistics import median
from time import perf_counter_ns, process_time
import tracemalloc
from unittest.mock import patch

from backend.api.stage5 import capture, view
from backend.core.engine import SimEngine
from backend.security.stage5.evidence import Settings
from backend.security.stage5.region import Regions
from backend.security.stage5.runtime import Stage5


def percentiles(samples):
    if not samples:
        return None
    values = sorted(samples)
    return dict(n=len(values), p50=round(median(values)/1000, 3),
                p95=round(values[int((len(values)-1)*.95)]/1000, 3),
                p99=round(values[int((len(values)-1)*.99)]/1000, 3))


def trial(seed, scenario, enabled, ticks, *, memory=False):
    sim = SimEngine(seed=seed, stage5_settings=Settings() if enabled else None)
    sim.set_config({"trust_mode": "adaptive"})
    sim.set_scenario(scenario)
    updates, regions, projections, steps, payloads = [], [], [], [], []
    traffic = Counter()
    first_detection = first_mitigation = first_block = None
    false_throttled_vehicle_ticks = 0
    record = sim._record_packet

    def observe_packet(src, dst, traffic_type, size, delivered, *args):
        if traffic_type == "SAFETY":
            traffic["safety_sent"] += 1
            traffic["safety_delivered"] += int(delivered)
        traffic["offered_bytes"] += size
        if delivered:
            traffic["delivered_bytes"] += size
        return record(src, dst, traffic_type, size, delivered, *args)
    sim._record_packet = observe_packet

    def timed(fn, dest):
        @wraps(fn)
        def measured(*args):
            begin = perf_counter_ns()
            result = fn(*args)
            dest.append(perf_counter_ns()-begin)
            return result
        return measured

    if memory:
        gc.collect()
        tracemalloc.start()
    cpu = process_time()
    with (
        patch.object(Stage5, "observe", timed(Stage5.observe, updates)),
        patch.object(Regions, "publish", timed(Regions.publish, regions)),
    ):
        for i in range(ticks):
            begin = perf_counter_ns()
            sim.step(.1)
            steps.append(perf_counter_ns()-begin)
            offender = sim.vehicles[sim.attacker]
            if scenario == "combined":
                if first_detection is None and offender.m2_stage != "NORMAL":
                    first_detection = sim.t
                if first_mitigation is None and sim._m3_policy(offender)[0] is not None:
                    first_mitigation = sim.t
                if first_block is None and offender.m2_stage == "BLOCK":
                    first_block = sim.t
            false_throttled_vehicle_ticks += sum(
                bool(v.m2_stage != "NORMAL" or sim._m3_policy(v)[0] is not None)
                for v in sim.vehicles.values() if v.mobility_active and (scenario == "normal" or v.id != sim.attacker)
            )
            if i % 5 == 0:
                with sim.lock:
                    sim.status()
                    begin = perf_counter_ns()
                    captured = capture(sim, "V01") if enabled else None
                if captured:
                    encoded = json.dumps(view(captured), separators=(",", ":")).encode()
                    projections.append(perf_counter_ns()-begin)
                    payloads.append(len(encoded)+len(',"stage5":'))
    cpu = process_time()-cpu
    retained, peak = tracemalloc.get_traced_memory() if memory else (None, None)
    if memory:
        tracemalloc.stop()
    stage5 = sim.stage5
    samples = [] if stage5 is None else [s.snapshot for s in stage5.active.values()]
    return dict(seed=seed, scenario=scenario, enabled=enabled, ticks=ticks, cpu_seconds=round(cpu, 4),
                update_us=percentiles(updates), region_publication_us=percentiles(regions),
                projection_us=percentiles(projections), step_us=percentiles(steps),
                bytes_per_selected_projection=(min(payloads), max(payloads)) if payloads else None,
                retained_traced_bytes=retained, peak_traced_bytes=peak, traffic=traffic,
                throughput_bps=round(traffic["delivered_bytes"]*8/sim.t),
                detection_seconds=first_detection, m3_mitigation_seconds=first_mitigation,
                m2_block_seconds=first_block, false_throttled_vehicle_ticks=false_throttled_vehicle_ticks,
                alpha_inferences=stage5.regions.inferences if stage5 else 0,
                beta_inferences=stage5.beta_inferences if stage5 else 0,
                support_at_end=sum(s.behavior is not None for s in samples),
                abstentions_at_end=sum(s.behavior is None for s in samples))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticks", type=int, default=600)
    parser.add_argument("--memory", action="store_true", help="Trace a separate short pair")
    args = parser.parse_args()
    if not 10 <= args.ticks <= 1200:
        parser.error("Use 10–1200 ticks per run")
    print(json.dumps(dict(platform=platform.platform(), python=platform.python_version(), units="microseconds")))
    cases = [(14, "combined")] if args.memory else [(seed, scenario) for seed in (14, 31)
                                                     for scenario in ("normal", "combined")]
    for seed, scenario in cases:
        for enabled in (False, True):
            print(json.dumps(trial(seed, scenario, enabled, args.ticks, memory=args.memory)), flush=True)


if __name__ == "__main__":
    main()
