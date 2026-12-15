"""Compare optional RSU placements with bounded Windows loopback workloads."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import asdict
import gc
import json
import os
import platform
from time import monotonic, perf_counter_ns, process_time, sleep
import tracemalloc

from backend.core.engine import SimEngine
from backend.core.handover import Completion, HandoverController
from backend.core.rsu_intelligence import open_rsu_publisher
from backend.core.rsu_recovery import RSURecovery, State
from backend.network.vehicle import Vehicle
from backend.security.intelligence import CLASSIFICATION, FIELDS, IntelligenceKey, RSUIntelligenceCache, encode_publication
from backend.security.intelligence_transport import LoopbackPublisher, windows_process_memory
from backend.security.rsu_worker_group import RSUWorkerGroup
from scripts.benchmark_stage7d import percentiles
from scripts.benchmark_stage7f import Replay, move
from scripts.benchmark_stage7g import recover


MIB = 1024**2
MODES = ("off", "shared", "grouped", "independent")


def host():
    result = dict(platform=platform.platform(), python=platform.python_version(),
                  cpu=os.environ.get("PROCESSOR_IDENTIFIER"), logical_cpus=os.cpu_count())
    if os.name != "nt":
        return result
    import ctypes as c

    class Memory(c.Structure):
        _fields_ = [("size", c.c_uint32), ("load", c.c_uint32)] + [
            (name, c.c_uint64) for name in ("physical", "available", "pagefile", "available_pagefile",
                                           "virtual", "available_virtual", "available_extended")]

    win32 = c.windll.kernel32
    memory = Memory(size=c.sizeof(Memory))
    idle, kernel, user = c.c_uint64(), c.c_uint64(), c.c_uint64()
    if win32.GlobalMemoryStatusEx(c.byref(memory)):
        result.update(total_ram=memory.physical, available_ram=memory.available)
    if win32.GetSystemTimes(c.byref(idle), c.byref(kernel), c.byref(user)):
        result.update(cpu_idle=idle.value, cpu_total=kernel.value + user.value)
    return result


def host_busy(before, after):
    elapsed = after.get("cpu_total", 0) - before.get("cpu_total", 0)
    if elapsed > 0:
        return 1 - (after["cpu_idle"] - before["cpu_idle"]) / elapsed


def proxy(subjects, scopes):
    sim = SimEngine(seed=14)
    sim.rsus = [{"id": f"RSU-{index + 1}"} for index in range(scopes)]
    sim.vehicles = {}
    for index in range(subjects):
        identifier = f"V{index + 1:02}"
        sim.vehicles[identifier] = Vehicle(identifier, 0, 0., 0., rsu=sim.rsus[index % scopes]["id"])
    return sim


class Placement:
    def __init__(self, sim, mode, *, trace=False):
        self.resources = ExitStack()
        self.groups, self.links, self.scopes = [], [], []
        if mode == "off":
            return
        try:
            for index, rsu in enumerate(sim.rsus):
                keys = tuple(IntelligenceKey(v.id, "serving") for v in sim.vehicles.values() if v.rsu == rsu["id"])
                if not keys:
                    continue
                reader = object()
                publisher = open_rsu_publisher(sim, rsu["id"], reader, keys, expires_at=90.)
                if mode == "shared":
                    target = RSUIntelligenceCache(publisher, reader)
                else:
                    if mode == "grouped" and index % 4 == 0:
                        self.groups.append(self.resources.enter_context(RSUWorkerGroup(trace=trace)))
                    group = self.groups[-1] if self.groups else None
                    target = self.resources.enter_context(LoopbackPublisher(publisher.grant, group=group,
                                                                          trace=trace and group is None))
                    self.links.append(target)
                self.scopes.append((publisher, reader, keys, target))
        except BaseException:
            self.close()
            raise

    def close(self):
        self.resources.close()


def deliver(publisher, reader, target, message, started, prepared):
    if isinstance(target, RSUIntelligenceCache):
        status = target.admit(publisher, message)
        admitted = perf_counter_ns()
        present = 0
        if status == "APPLIED":
            present = sum(target.read(reader, key, classification=CLASSIFICATION[key.kind]) is not None
                          for key, _ in message.records)
        return dict(status=status, available=admitted, admitted=admitted, decoded_end=prepared,
                    read=perf_counter_ns(), present=present, application_bytes=0, frame_bytes=0)
    future = target.submit(message, logical_now=message.issued_at, ready_ns=started, prepared_ns=prepared)
    if future is None:
        raise RuntimeError(target.failure)
    return future


def collect(result):
    return result if type(result) is dict else result.result(timeout=6.)


def cohort(mode, subjects, scopes, *, rounds=24, rate=1, trace=False):
    before_host = host()
    if before_host.get("available_ram", 1024 * MIB) < 512 * MIB:
        return dict(skipped="available RAM below 512 MiB", host=before_host)
    sim = proxy(subjects, scopes)
    gc.collect()
    if trace:
        tracemalloc.start()
    baseline_memory = windows_process_memory()
    setup = perf_counter_ns()
    placement = Placement(sim, mode, trace=trace)
    setup_ms = (perf_counter_ns() - setup) / 1e6
    counts, bytes_by_rsu, samples = Counter(), defaultdict(Counter), defaultdict(list)
    payload_counts = Counter()
    group_stats, admitted_snapshots = [], []
    deadline = monotonic() + 45
    try:
        for pub, reader, keys, target in placement.scopes:
            started = perf_counter_ns()
            for key in keys:
                pub.refresh(key)
            snap = pub.snapshot(reader)
            admitted_snapshots.append(collect(deliver(pub, reader, target, snap, started, perf_counter_ns())))
        assert all(report["status"] == "APPLIED" for report in admitted_snapshots)
        cpu, clock = process_time(), perf_counter_ns()
        host_clock = host()
        for tick in range(rounds):
            if monotonic() > deadline:
                raise TimeoutError("Cohort exceeded 45 seconds")
            sim.t += 1 / rate
            for index, vehicle in enumerate(sim.vehicles.values()):
                if (index + tick) % 4 == 0:  # intentionally retain many unchanged subjects
                    vehicle.reputation = .85 if vehicle.reputation == 1. else 1.
            for pub, reader, keys, target in placement.scopes:
                batch = []
                for key in keys:
                    started = perf_counter_ns()
                    message = pub.refresh(key)
                    prepared = perf_counter_ns()
                    samples["preparation"].append(prepared - started)
                    if message is None:
                        counts["suppressed"] += 1
                        continue
                    batch.append((key, message, started, prepared, deliver(pub, reader, target, message, started, prepared)))
                for key, message, started, prepared, pending in batch:
                    receipt = collect(pending)
                    assert (receipt["status"], receipt["present"]) == ("APPLIED", 1), receipt["status"]
                    counts["admitted"] += 1
                    for kind in ("application_bytes", "frame_bytes"):
                        bytes_by_rsu[pub.rsu][kind] += receipt[kind]
                    payload_counts[message.records[0][1].values] += 1
                    counts["max_routine_encoded_bytes"] = max(counts["max_routine_encoded_bytes"],
                                                               receipt["application_bytes"])
                    samples["available"].append(receipt["available"] - started)
                    samples["admission"].append(receipt["admitted"] - receipt["decoded_end"])
                    samples["read"].append(receipt["read"] - receipt["admitted"])
                    if "serialized" in receipt:
                        samples["serialization"].append(receipt["serialized"] - receipt["serialization_started"])
                    if tick % 8 == 0 and key == keys[-1]:
                        stamp = perf_counter_ns()
                        duplicate = collect(deliver(pub, reader, target, message, stamp, stamp))
                        assert duplicate["status"] == "DUPLICATE"
                        counts["duplicates"] += 1
                        for kind in ("application_bytes", "frame_bytes"):
                            bytes_by_rsu[pub.rsu][kind] += duplicate[kind]
        elapsed_s = (perf_counter_ns() - clock) / 1e9
        controller_cpu = process_time() - cpu
        after_host = host()
        timing = {name: dict(n=len(values), ms=percentiles(values, 1e6)) for name, values in samples.items()}
        samples.clear()
        if trace:
            gc.collect()
        live_memory = windows_process_memory()
        retained = tracemalloc.get_traced_memory() if trace else None
        group_stats = [group.metrics() for group in placement.groups]
    finally:
        placement.close()
        if trace:
            tracemalloc.stop()
    workers = group_stats or [link.stats for link in placement.links]
    assert all(report is not None for report in workers)
    worker_cpu = sum(report["cpu_seconds"] for report in workers)
    committed = sum((report["process_memory"] or {}).get("private_commit") or 0 for report in workers)
    commit_metrics = [baseline_memory, live_memory, *(report["process_memory"] for report in workers)]
    private_delta = None
    if all(metric and metric["private_commit"] is not None for metric in commit_metrics):
        private_delta = live_memory["private_commit"] - baseline_memory["private_commit"] + committed
    value_bytes = sum(count * len(json.dumps(dict(zip(FIELDS["serving"], values)), separators=(",", ":")))
                      for values, count in payload_counts.items())
    per_worker = ([sum(bytes_by_rsu[link.rsu]["frame_bytes"] for link in placement.links[index:index + 4])
                   for index in range(0, len(placement.links), 4)] if mode == "grouped" else
                  [bytes_by_rsu[link.rsu]["frame_bytes"] for link in placement.links])
    return dict(subjects=subjects, scopes=scopes, logical_seconds=rounds / rate, setup_ms=setup_ms,
                controller_cpu_s=controller_cpu, worker_cpu_s=worker_cpu, elapsed_s=elapsed_s,
                host_busy=host_busy(host_clock, after_host), available_ram=after_host.get("available_ram"),
                operations=counts, phases=timing, distinct_update_value_bytes=value_bytes,
                snapshot_bytes=sum(r["frame_bytes"] for r in admitted_snapshots),
                bytes_by_rsu=dict(bytes_by_rsu), worker_framed_bytes=per_worker,
                controller_memory_before=baseline_memory, controller_memory_live=live_memory,
                controller_memory_after=windows_process_memory(), controller_python=retained,
                workers=workers, incremental_private_commit=private_delta,
                max_queue=max((link.high_water for link in placement.links), default=0),
                cleaned=all(group.exitcode is not None for group in placement.groups) and
                all(link.reaped for link in placement.links))


def handovers(mode):
    sim = SimEngine(seed=14)
    controller, reader = HandoverController(sim), object()
    move(sim, 1)
    timings = defaultdict(list)
    with ExitStack() as resources:
        group = resources.enter_context(RSUWorkerGroup()) if mode == "grouped" else None
        idle = group.metrics() if group else None
        for index in range(12):
            subject = move(sim, index)
            ticket = controller.begin(controller.ownership(subject), reader)
            association = ticket.association
            if mode == "shared":
                assert controller.deliver_local(ticket) is not None
                done = controller.poll(ticket)
            else:
                grant = controller.grant(ticket)
                with LoopbackPublisher(grant, group=group) as link:
                    timings["socket_and_connection"].append(link.connected_ns - ticket.sync_started_ns)
                    timings["authenticated_handshake_tail"].append(link.connected_ns - link.authenticated_ns)
                    timings["worker_initialization"].append(link.clock["worker_initialized_ns"] - link.clock["worker_entry_ns"])
                    timings["first_frame_from_worker_init"].append(link.authenticated_ns - link.clock["worker_initialized_ns"])
                    if group is None:
                        timings["spawn_call"].append(link.spawn_returned_ns - link.spawn_started_ns)
                        timings["spawn_to_worker_entry"].append(link.clock["worker_entry_ns"] - link.spawn_started_ns)
                    assert controller.offer(ticket, link)
                    deadline = monotonic() + 2.
                    done = controller.poll(ticket)
                    while done == "WAITING_FOR_INTELLIGENCE" and monotonic() < deadline:
                        sleep(.001)
                        done = controller.poll(ticket)
                    assert isinstance(done, Completion), done
                    timings["connection_to_snapshot_admission"].append(done.intelligence_ns - link.connected_ns)
            assert isinstance(done, Completion), done
            timings["ownership_fence"].append(association.fenced_ns - association.triggered_ns)
            timings["admission_to_ready"].append(done.completed_ns - done.intelligence_ns)
            timings["total"].append(done.completed_ns - association.triggered_ns)
        group_startup_ms = (group.ready_ns - group.started_ns) / 1e6 if group else None
    return dict(samples=12, phases_ms={key: percentiles(values, 1e6) for key, values in timings.items()},
                prestart_ms=group_startup_ms, prestart_resources=idle)


def rebinds(subjects=32):
    sim = proxy(subjects, 1)
    authority = HandoverController(sim)
    owners = tuple(authority.ownership(subject) for subject in sim.vehicles)
    elapsed, framed = [], []
    with RSUWorkerGroup() as group, RSURecovery(sim, owners, worker_group=group) as session:
        assert session.service() == State.HEALTHY
        for _ in range(12):
            started = perf_counter_ns()
            session._link.close(abort=True)
            assert session.service() == State.DISCONNECTED
            assert recover(session) == State.RESTORED, session.reason
            elapsed.append(session.last_receipt.ready_ns - started)
            framed.append(session.last_receipt.frame_bytes)
    return dict(subjects=subjects, samples=len(elapsed), ms=percentiles(elapsed, 1e6),
                min_max_framed_bytes=[min(framed), max(framed)], retired_channels=session.retired_sessions,
                group_reaped=group.exitcode == 0)


def matched_packets(mode, trust):
    sim = Replay(seed=14, mobility_model="lane_v2" if trust == "adaptive" else "legacy")
    if trust == "adaptive":
        sim.set_config({"trust_mode": trust})
    sim.set_scenario("combined")
    group = None
    with ExitStack() as cleanup:
        if mode == "grouped":
            group = cleanup.enter_context(RSUWorkerGroup())
        authority, reader = HandoverController(sim), object()
        previous = {v.id: v.association_epoch for v in sim.vehicles.values()}
        synced = 0
        worker_cpu = group.metrics()["cpu_seconds"] if group else 0.
        cpu, start = process_time(), perf_counter_ns()
        for _ in range(600):
            sim.step(.1)
            if group is None:
                continue
            for vehicle in sim.vehicles.values():
                if previous[vehicle.id] == vehicle.association_epoch:
                    continue
                previous[vehicle.id] = vehicle.association_epoch
                if vehicle.rsu:
                    ticket = authority.begin(authority.ownership(vehicle.id), reader)
                    with LoopbackPublisher(authority.grant(ticket), group=group) as link:
                        assert authority.offer(ticket, link)
                        deadline = monotonic() + 2.
                        outcome = authority.poll(ticket)
                        while outcome == "WAITING_FOR_INTELLIGENCE" and monotonic() < deadline:
                            sleep(.001)
                            outcome = authority.poll(ticket)
                        assert isinstance(outcome, Completion), outcome
                        synced += 1
        controller_cpu, elapsed = process_time() - cpu, (perf_counter_ns() - start) / 1e9
        worker_cpu = group.metrics()["cpu_seconds"] - worker_cpu if group else 0.
    return sim, dict(synced=synced, controller_cpu_s=controller_cpu, worker_cpu_s=worker_cpu, wall_s=elapsed)


def checked_traffic():
    result = {}
    for trust in ("legacy", "adaptive"):
        reference, off = matched_packets("off", trust)
        grouped, on = matched_packets("grouped", trust)
        assert reference.status() == grouped.status() and reference.simulation_report() == grouped.simulation_report()
        assert reference.safety == grouped.safety
        result[trust] = dict(baseline=off, grouped=on, safety=grouped.safety, totals=grouped.status()["stats"])
    return result


def m3_evidence():
    result = {}
    for trust in ("legacy", "adaptive"):
        sim = SimEngine(seed=14)
        sim.set_config({"trust_mode": trust})
        vehicle = sim.vehicles["V01"]
        samples = []
        for sample in range(600):
            sim.t = sample / 10
            # Stationary, source-bound safety records after modeled delivery.
            payload = json.dumps(dict(vehicle_id=vehicle.id, timestamp=sim.t, x=vehicle.x, y=vehicle.y, speed=0.)).encode()
            started = perf_counter_ns()
            evidence = sim.receive_safety_message(vehicle.id, payload)
            samples.append(perf_counter_ns() - started)
            assert evidence is not None and evidence.consistent
        result[trust] = dict(n=len(samples), ms=percentiles(samples, 1e6))
    return result


def encoding_comparison():
    sim = proxy(12, 1)
    reader = object()
    keys = tuple(IntelligenceKey(vid, "serving") for vid in sim.vehicles)
    pub = open_rsu_publisher(sim, "RSU-1", reader, keys, expires_at=5.)
    update = pub.refresh(keys[0])
    for key in keys[1:]:
        pub.refresh(key)
    snapshot = pub.snapshot(reader)

    def old(message):
        data = asdict(message)
        for index, (key, record) in enumerate(message.records):
            if record is not None:
                data["records"][index][1]["values"] = dict(zip(FIELDS[key.kind], record.values))
        if not message.snapshot:
            data["classification"] = CLASSIFICATION[message.records[0][0].kind]
        return json.dumps(data, separators=(",", ":"), allow_nan=False).encode("ascii")

    results = {}
    for name, message in (("incremental", update), ("snapshot_12", snapshot)):
        assert old(message) == encode_publication(message)
        samples = [[], []]
        for index in range(600):
            order = (0, 1) if index % 2 else (1, 0)
            for item in order:
                function = (old, encode_publication)[item]
                started = perf_counter_ns()
                function(message)
                samples[item].append(perf_counter_ns() - started)
        results[name] = dict(n=600, before_us=percentiles(samples[0], 1e3), after_us=percentiles(samples[1], 1e3))
    return results


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--timing-only", action="store_true")
    selection.add_argument("--checks-only", action="store_true")
    args = parser.parse_args(argv)
    initial = host()
    if initial.get("available_ram", 1024 * MIB) < 512 * MIB:
        parser.error("available RAM below 512 MiB")
    report = dict(host_start=initial)
    if not args.checks_only:
        report["handovers"] = {mode: handovers(mode) for mode in ("shared", "grouped", "independent")}
    if not args.timing_only:
        report["matched"] = checked_traffic()
        report["m3_evidence"] = m3_evidence()
        report["encoding"] = encoding_comparison()
        report["cohorts"] = {mode: cohort(mode, 12, 3) for mode in MODES}
    if not args.timing_only and not args.checks_only:
        report["rebind"] = rebinds()
        report["repetition"] = {mode: cohort(mode, 12, 3, rate=4) for mode in MODES}
        report["allocation_trace"] = {mode: cohort(mode, 12, 3, rounds=8, trace=True) for mode in MODES}
        report["scales"] = {f"{n}/{r}/{mode}": cohort(mode, n, r, rate=4)
                            for n, r, mode in ((50, 3, "shared"), (50, 5, "shared"), (50, 5, "grouped"),
                                               (100, 10, "shared"), (250, 25, "shared"))}
    report["host_end"] = host()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
