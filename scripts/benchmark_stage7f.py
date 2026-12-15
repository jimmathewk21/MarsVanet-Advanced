"""Bounded Windows-portable handover replay and timing, with no native networking."""

from collections import Counter
import gc
import json
import platform
from time import monotonic, perf_counter_ns, process_time, sleep
import tracemalloc

from backend.core.engine import SimEngine
from backend.core.handover import Completion, HandoverController
from backend.security.intelligence_transport import LoopbackPublisher
from scripts.benchmark_stage7d import percentiles


class Replay(SimEngine):
    def __init__(self, **kwargs):
        self.handover_packets = Counter()
        self.safety = Counter()
        super().__init__(**kwargs)

    def _record_packet(self, src, dst, traffic, size, delivered, reason, route, link, meter):
        super()._record_packet(src, dst, traffic, size, delivered, reason, route, link, meter)
        if traffic == "SAFETY":
            self.safety["offered"] += 1
            self.safety["delivered"] += delivered
        subject = self.vehicles.get(src)
        change = subject.association_change if subject else None
        if change and change.previous_rsu and self.t - change.simulated_at <= 1.:
            self.handover_packets[f"{traffic} offered"] += 1
            self.handover_packets[f"{traffic} delivered"] += delivered


def adopt(controller, subject, reader):
    ticket = controller.begin(controller.ownership(subject), reader)
    assert controller.begin(ticket.ownership, reader) is ticket
    assert controller.deliver_local(ticket) is not None
    assert controller.deliver_local(ticket) is None
    done = controller.poll(ticket)
    assert isinstance(done, Completion), done
    return done


def timing(results):
    stamps = (
        ("ownership_update", lambda row: row.handover.association.fenced_ns),
        ("intelligence_available", lambda row: row.intelligence_ns),
        ("incoming_policy_ready", lambda row: row.policy_ready_ns),
        ("portable_completion", lambda row: row.completed_ns),
    )
    return {name: percentiles([end(row) - row.handover.association.triggered_ns for row in results], 1e6)
            for name, end in stamps}


def replay(mode, enabled):
    model = "legacy" if mode == "legacy" else "lane_v2"
    sim = Replay(seed=14, mobility_model=model)
    if mode == "adaptive":
        sim.set_config({"trust_mode": "adaptive"})
    sim.set_scenario("combined")
    controller, reader = HandoverController(sim), object()
    previous = {v.id: v.association_change for v in sim.vehicles.values()}
    results = []
    start = process_time()
    coordination_cpu = 0.
    for _ in range(600):
        sim.step(.1)
        if enabled:
            started = process_time()
            for vehicle in sim.vehicles.values():
                change = vehicle.association_change
                if change is not previous[vehicle.id]:
                    previous[vehicle.id] = change
                    if vehicle.rsu:
                        results.append(adopt(controller, vehicle.id, reader))
            coordination_cpu += process_time() - started
    cpu = process_time() - start
    return sim, results, cpu, coordination_cpu


def paired(mode):
    baseline, _, baseline_cpu, _ = replay(mode, False)
    sim, results, cpu, coordination_cpu = replay(mode, True)
    assert baseline.status() == sim.status()
    assert baseline.simulation_report() == sim.simulation_report()
    assert baseline.safety == sim.safety and baseline.handover_packets == sim.handover_packets
    report = sim.simulation_report()["summary"]
    return dict(legitimate=[report["legitimate_delivered"], report["legitimate_sent"]],
                attack_denied=[report["attack_sent"] - report["attack_delivered"], report["attack_sent"]],
                safety=sim.safety, first_second_after_direct_handover=sim.handover_packets,
                counted_handovers=report["handovers"], synced=len(results), duplicate_deliveries_avoided=len(results),
                cpu_seconds=[baseline_cpu, cpu], instrumented_coordination_cpu_s=coordination_cpu,
                timing_ms=timing(results))


def move(sim, index):
    vehicle = sim.vehicles["V01"]
    target = sim.rsus[index % 2]
    vehicle.x, vehicle.y = target["x"], target["y"]
    sim._associate()
    return vehicle.id


def memory(enabled):
    sim = SimEngine(seed=14)
    reader = object()
    move(sim, 1)
    gc.collect()
    tracemalloc.start()
    controller = HandoverController(sim) if enabled else None
    for index in range(120):
        subject = move(sim, index)
        if controller:
            adopt(controller, subject, reader)
    gc.collect()
    result = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result


def interprocess():
    sim = SimEngine(seed=14)
    controller, reader = HandoverController(sim), object()
    move(sim, 1)
    results = []
    child_cpu = 0.
    child_working_sets = []
    start = process_time()
    for index in range(20):
        subject = move(sim, index)
        ticket = controller.begin(controller.ownership(subject), reader)
        with LoopbackPublisher(controller.grant(ticket)) as link:
            assert controller.offer(ticket, link)
            deadline = monotonic() + 5
            done = controller.poll(ticket)
            while done == "WAITING_FOR_INTELLIGENCE" and monotonic() < deadline:
                sleep(.001)
                done = controller.poll(ticket)
            assert isinstance(done, Completion), done
            results.append(done)
        assert link.worker_exitcode == 0
        child_cpu += link.stats["cpu_seconds"]
        if link.stats["working_set"] is not None:
            child_working_sets.append(link.stats["working_set"])
    return dict(synced=len(results), timing_ms=timing(results), controller_cpu_s=process_time() - start,
                child_serve_cpu_s=child_cpu, sampled_worker_working_set_bytes=child_working_sets,
                mean_application_bytes=sum(row.application_bytes for row in results) / len(results),
                mean_frame_bytes=sum(row.frame_bytes for row in results) / len(results))


def recovery():
    sim = SimEngine(seed=14)
    controller, reader = HandoverController(sim), object()
    subject = move(sim, 1)
    results = []
    for index in range(20):
        move(sim, index)
        sim.vehicles[subject].blocked_until = sim.t + .2
        owner = controller.ownership(subject)
        old = controller.begin(owner, reader)
        assert controller.deliver_local(old) is not None
        sim.t += .2
        assert controller.poll(old) == "EXPIRED_INTELLIGENCE"
        failed = perf_counter_ns()
        new = controller.begin(owner, reader, retry=old)
        assert controller.deliver_local(new) is not None
        done = controller.poll(new)
        assert isinstance(done, Completion), done
        results.append(done.completed_ns - failed)
    return dict(samples=len(results), expiry_recovery_ms=percentiles(results, 1e6))


def main():
    print(json.dumps(dict(platform=platform.platform(), python=platform.python_version(),
                          matched={mode: paired(mode) for mode in ("legacy", "adaptive")},
                          cold_worker=interprocess(), recovery=recovery(),
                          python_retained_peak_bytes=[memory(False), memory(True)]), indent=2))


if __name__ == "__main__":
    main()
