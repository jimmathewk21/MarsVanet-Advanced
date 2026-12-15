"""Bounded, authenticated same-host transport benchmark. No native networking."""

from contextlib import ExitStack
import gc
import json
import os
import platform
from time import perf_counter_ns, process_time
import tracemalloc

from backend.core.engine import SimEngine
from backend.core.rsu_intelligence import open_rsu_publisher
from backend.security.intelligence import IntelligenceKey
from backend.security.intelligence_transport import LoopbackPublisher, windows_working_set
from scripts.benchmark_stage7d import percentiles


def workload(mode, *, trace=False):
    sim = SimEngine(seed=14)
    sim.set_scenario("combined")
    if trace:
        gc.collect()
        tracemalloc.start()

    with ExitStack() as stack:
        streams = []
        if mode != "off":
            for rsu in sim.rsus:
                keys = tuple(IntelligenceKey(v.id, "serving") for v in sim.vehicles.values()
                             if v.rsu == rsu["id"])
                if keys:
                    reader = object()
                    authority = open_rsu_publisher(sim, rsu["id"], reader, keys, expires_at=90.)
                    link = stack.enter_context(LoopbackPublisher(authority.grant, trace=trace))
                    streams.append((reader, authority, link, keys))
        start_cpu = process_time()
        results, recovered = [], []

        def enqueue(link, message, ready, started, prepared):
            future = link.submit(message, logical_now=sim.t, ready_ns=ready,
                                 prepare_started_ns=started, prepared_ns=prepared)
            if future is None:
                raise RuntimeError(f"Publication refused: {link.failure}")
            return future

        def snapshot(reader, authority, link):
            ready = perf_counter_ns()
            message = authority.snapshot(reader)
            prepared = perf_counter_ns()
            result = enqueue(link, message, ready, ready, prepared).result(timeout=6)
            assert result["status"] in ("APPLIED", "DUPLICATE"), result["status"]
            results.append(result)
            return result

        for reader, authority, link, _ in streams:
            snapshot(reader, authority, link)
        for step in range(600):
            sim.step(.1)
            if step % 10:
                continue
            tick_ready = perf_counter_ns()
            for reader, authority, link, keys in streams:
                updates = []
                for key in keys:
                    started = perf_counter_ns()
                    message = authority.refresh(key)
                    prepared = perf_counter_ns()
                    if message is not None:
                        updates.append((message, tick_ready, started, prepared))
                if mode == "recovery" and step in range(50, 551, 50) and len(updates) >= 2:
                    outcome = enqueue(link, *updates[1]).result(timeout=6)
                    assert outcome["status"] == "GAP", outcome["status"]
                    results.append(outcome)
                    repaired = snapshot(reader, authority, link)
                    recovered.append(repaired["available"] - outcome["admitted"])
                    continue
                pending = []
                for update in updates:
                    future = enqueue(link, *update)
                    if mode == "steady":
                        outcome = future.result(timeout=6)
                        results.append(outcome)
                        if outcome["status"] == "GAP":
                            repaired = snapshot(reader, authority, link)
                            recovered.append(repaired["available"] - outcome["admitted"])
                            # The snapshot already contains the rest of this batch.
                            break
                    else:
                        pending.append(future)
                    if mode == "burst" and step % 50 == 0:
                        pending.append(enqueue(link, *update))
                batch = [future.result(timeout=6) for future in pending]
                results.extend(batch)
                for outcome in batch:
                    if outcome["status"] == "GAP":
                        repaired = snapshot(reader, authority, link)
                        recovered.append(repaired["available"] - outcome["admitted"])
                        break
        cpu = process_time() - start_cpu
        if trace:
            results.clear()
            gc.collect()
            memory = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        else:
            memory = None
    for _, _, link, _ in streams:
        if link.stats is None:
            raise RuntimeError(f"Worker ended without measurement report: {link.failure}")
    return dict(results=results, recovered=recovered, counters=dict(sim.totals), cpu=cpu,
                scopes=[link.stats for _, _, link, _ in streams], memory=memory,
                clocks=[link.clock for _, _, link, _ in streams],
                high_water=max((link.high_water for _, _, link, _ in streams), default=0),
                working_set=windows_working_set())


def summarize(run):
    results = run["results"]
    available = [row for row in results if row["present"] == 1 and not row["snapshot"]]
    spans = {
        "ready_to_available": ("ready", "available"),
        "prepare": ("prepare_started", "prepared"),
        "queue": ("queued", "serialization_started"),
        "serialize": ("serialization_started", "serialized"),
        "transport": ("sent", "arrived"),
        "authentication": ("arrived", "authenticated"),
        "deserialize": ("decoded", "decoded_end"),
        "validate_and_admit": ("decoded_end", "admitted"),
        "available_to_read": ("available", "read"),
        "available_to_ack": ("available", "acknowledged"),
    }
    latencies = {}
    for name, (start, end) in spans.items():
        samples = [row[end] - row[start] for row in available]
        assert all(value >= 0 for value in samples), name
        latencies[name] = percentiles(samples, 1e3)
    assert all(row["status"] in ("APPLIED", "GAP", "DUPLICATE") for row in results)
    workers = [scope["cpu_seconds"] for scope in run["scopes"]]
    framed_by_rsu = {rsu: sum(row["frame_bytes"] for row in results if row["rsu"] == rsu)
                    for rsu in {row["rsu"] for row in results}}
    burst_bytes = max(sum(other["frame_bytes"] for other in results
                          if other["rsu"] == row["rsu"] and row["logical"] <= other["logical"] < row["logical"] + 2)
                      for row in results)
    return dict(samples=len(available), latency_us=latencies, controller_cpu_s=run["cpu"],
                worker_cpu_s=workers, total_cpu_s=run["cpu"] + sum(workers),
                transmissions=len(results), duplicates=sum(row["status"] == "DUPLICATE" for row in results),
                withdrawals=sum(row["status"] == "APPLIED" and not row["snapshot"] and row["present"] == 0
                                for row in results),
                snapshots=sum(row["snapshot"] for row in results),
                gaps=sum(row["status"] == "GAP" for row in results),
                resync_us=percentiles(run["recovered"], 1e3),
                queue_high_water=run["high_water"],
                application_bytes=sum(row["application_bytes"] for row in results),
                framed_bytes=sum(row["frame_bytes"] for row in results),
                framed_bytes_by_rsu=framed_by_rsu, max_two_simulated_seconds_bytes=burst_bytes,
                acknowledgement_bytes=sum(row["acknowledgement_bytes"] for row in results),
                max_update_bytes=max(row["application_bytes"] for row in results if not row["snapshot"]),
                working_set=[run["working_set"], [scope["working_set"] for scope in run["scopes"]]],
                clocks=run["clocks"])


def main():
    baseline = workload("off")
    report = {"host": platform.platform(), "logical_cpus": os.cpu_count(),
              "baseline_controller_cpu_s": baseline["cpu"]}
    for mode in ("steady", "burst", "recovery"):
        run = workload(mode)
        assert run["counters"] == baseline["counters"]
        report[mode] = summarize(run)
    before, after = workload("off", trace=True), workload("steady", trace=True)
    assert before["counters"] == after["counters"]
    report["retained_peak_python_bytes"] = dict(controller_off=before["memory"],
                                                controller_on=after["memory"],
                                                rsu=[scope["memory"] for scope in after["scopes"]])
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
