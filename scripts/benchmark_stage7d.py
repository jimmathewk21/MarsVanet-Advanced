"""Local RSU publication benchmark. No sockets, inference or native dependencies."""

import gc
import json
import math
import time
import tracemalloc

from backend.core.engine import SimEngine
from backend.core.rsu_intelligence import open_rsu_publisher
from backend.security.intelligence import IntelligenceKey, RSUIntelligenceCache, encode_update


def profile(enabled, trace=False):
    engine = SimEngine(seed=14)
    engine.set_scenario("combined")
    phases = {name: [] for name in ("prepare", "admit", "read", "duplicate")}
    sizes, ticks = [], []
    suppressed = publications = 0
    streams = []
    gc.collect()
    if trace:
        tracemalloc.start()
    if enabled:
        for rsu in engine.rsus:
            keys = tuple(IntelligenceKey(v.id, "serving") for v in engine.vehicles.values()
                         if v.rsu == rsu["id"])
            if not keys:
                continue
            reader = object()
            publisher = open_rsu_publisher(engine, rsu["id"], reader, keys, expires_at=90.)
            cache = RSUIntelligenceCache(publisher, reader)
            cache.admit(publisher, publisher.snapshot(reader))
            streams.append((publisher, reader, cache, keys))
    cpu = time.process_time()
    for tick in range(600):
        start = time.perf_counter_ns()
        engine.step(.1)
        ticks.append(time.perf_counter_ns() - start)
        if tick % 10:
            continue
        for publisher, reader, cache, keys in streams:
            for key in keys:
                start = time.perf_counter_ns()
                update = publisher.refresh(key)
                phases["prepare"].append(time.perf_counter_ns() - start)
                if update is None:
                    suppressed += 1
                else:
                    publications += 1
                    start = time.perf_counter_ns()
                    assert cache.admit(publisher, update) == "APPLIED"
                    phases["admit"].append(time.perf_counter_ns() - start)
                    start = time.perf_counter_ns()
                    assert cache.admit(publisher, update) == "DUPLICATE"
                    phases["duplicate"].append(time.perf_counter_ns() - start)
                    sizes.append(len(encode_update(update)))
                start = time.perf_counter_ns()
                cache.read(reader, key, classification="serving")
                phases["read"].append(time.perf_counter_ns() - start)
    result = dict(cpu_seconds=time.process_time() - cpu, ticks=ticks, phases=phases,
                  publications=publications, suppressed=suppressed, sizes=sizes,
                  counters=dict(engine.totals))
    if trace:
        # Measure retained state without the benchmark's sample log.
        for samples in (*phases.values(), sizes, ticks):
            samples.clear()
        gc.collect()
        result["memory_bytes"] = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    return result


def percentiles(samples, scale):
    ordered = sorted(samples)
    return [round(ordered[math.ceil(len(ordered) * fraction) - 1] / scale, 3)
            for fraction in (.5, .95, .99)] if ordered else []


def main():
    before, after = profile(False), profile(True)
    assert before["counters"] == after["counters"]
    memory_before = profile(False, trace=True)["memory_bytes"]
    memory_after = profile(True, trace=True)["memory_bytes"]
    print(json.dumps({
        "cpu_seconds": [round(before["cpu_seconds"], 4), round(after["cpu_seconds"], 4)],
        "tick_ms": [percentiles(run["ticks"], 1e6) for run in (before, after)],
        "local_us": {name: percentiles(samples, 1e3) for name, samples in after["phases"].items()},
        "phase_samples": {name: len(samples) for name, samples in after["phases"].items()},
        "publications": after["publications"],
        "no_update": after["suppressed"],
        "update_bytes": [min(after["sizes"]), max(after["sizes"])],
        "python_retained_peak_bytes": [memory_before, memory_after],
    }, indent=2))


if __name__ == "__main__":
    main()
