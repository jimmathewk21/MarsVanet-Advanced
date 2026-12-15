"""Bounded Stage 7G replay, fault timing and cleanup measurements on loopback."""

from contextlib import ExitStack
import gc
import json
import platform
from time import perf_counter_ns, process_time, sleep
import tracemalloc
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.core.handover import HandoverController
from backend.core.rsu_recovery import RSURecovery, State
from backend.security.intelligence_transport import windows_working_set
from scripts.benchmark_stage7d import percentiles
from scripts.benchmark_stage7f import Replay


def recover(session):
    """Follow the bounded retry schedule, including failed attempts in elapsed time."""
    for _ in range(5):
        delay = session.retry_at_ns - perf_counter_ns()
        if delay > 0:
            sleep(delay / 1e9)
        state = session.service()
        if state not in (State.DEGRADED, State.DISCONNECTED):
            return state
    return session.state


def replay(mode, inject):
    sim = Replay(seed=14, mobility_model="legacy" if mode == "legacy" else "lane_v2")
    if mode == "adaptive":
        sim.set_config({"trust_mode": "adaptive"})
    sim.set_scenario("combined")
    authority = HandoverController(sim)
    outcomes = []
    start = process_time()
    with ExitStack() as resources:
        scopes = []
        for tick in range(600):
            sim.step(.1)
            if not inject:
                continue
            if tick == 180:
                for rsu in sim.rsus[:2]:
                    owners = [authority.ownership(v.id) for v in sim.vehicles.values() if v.rsu == rsu["id"]]
                    if not owners:
                        continue
                    session = resources.enter_context(RSURecovery(sim, (owners[0],)))
                    assert session.service() == State.HEALTHY, session.reason
                    scopes.append(session)
                assert len(scopes) == 2
                for session in scopes:
                    session._link.close(abort=True)
                    assert session.service() == State.DISCONNECTED
            elif tick == 190:
                for session in scopes:
                    assert not session.ready
                    state = recover(session)
                    outcomes.append((state.value, session.reason))
    return sim, outcomes, process_time() - start


def matched(mode):
    baseline, _, before_cpu = replay(mode, False)
    faulted, outcomes, after_cpu = replay(mode, True)
    assert faulted.status() == baseline.status()
    assert faulted.simulation_report() == baseline.simulation_report()
    assert faulted.safety == baseline.safety
    counts = faulted.totals
    return dict(legitimate=[counts["legitimate_delivered"], counts["legitimate_sent"]],
                attack_denied=[counts["attack_sent"] - counts["attack_delivered"], counts["attack_sent"]],
                safety=faulted.safety, controller_cpu_s=[before_cpu, after_cpu], outage_outcomes=outcomes)


def scope_fixture():
    sim = SimEngine(seed=14)
    target = sim.rsus[0]
    for vehicle in sim.vehicles.values():
        vehicle.x, vehicle.y = target["x"], target["y"]
    sim._associate()
    controller = HandoverController(sim)
    return sim, tuple(controller.ownership(subject) for subject in sim.vehicles)


def timed_case(session, sim, fault, iteration):
    injected = perf_counter_ns()
    if fault == "gap":
        vehicle = sim.vehicles["V01"]
        sim.t += .05
        vehicle.reputation = .8
        assert session._publisher.refresh(session._keys[vehicle.id]) is not None  # deliberately omit revision
        sim.t += .05
        vehicle.reputation = .7
        assert session.publish(vehicle.id) == State.DEGRADED
        assert session.reason == "GAP"
    else:
        link = session._link
        if iteration % 2:
            link.close()  # graceful worker disconnection, serving-loop CPU available
        else:
            link._process.terminate()  # only the worker created by this benchmark
            link._process.join(2.)
            assert link.worker_exited
        assert session.service() == State.DISCONNECTED
    assert not session.ready
    state = recover(session)
    return injected, state, session.reason, session.last_receipt, session.last_transport_stats


def phases(samples):
    names = dict(detection=[], retry_wait=[], reconcile=[], snapshot_to_availability=[], readiness=[], total=[],
                 cold_connect=[], spawn_return_to_auth=[], snapshot_mac=[])
    for injected, result in samples:
        names["detection"].append(result.detected_ns - injected)
        names["retry_wait"].append(result.attempt_ns - result.detected_ns)
        names["reconcile"].append(result.reconciled_ns - (result.connected_ns or result.attempt_ns))
        names["snapshot_to_availability"].append(result.available_ns - result.reconciled_ns)
        names["readiness"].append(result.ready_ns - result.available_ns)
        names["total"].append(result.ready_ns - injected)
        names["snapshot_mac"].append(result.frame_authentication_ns)
        if result.connected_ns is not None:
            names["cold_connect"].append(result.connected_ns - result.attempt_ns)
            names["spawn_return_to_auth"].append(result.authenticated_ns - result.spawned_ns)
    return {name: percentiles(delays, 1e6) for name, delays in names.items() if delays}


def timing(fault):
    sim, owners = scope_fixture()
    samples, failures = [], []
    worker_cpu = []
    start = process_time()
    with RSURecovery(sim, owners) as session:
        assert session.service() == State.HEALTHY, session.reason
        for iteration in range(20):
            injected, state, reason, result, stats = timed_case(session, sim, fault, iteration)
            if state != State.RESTORED:
                failures.append(dict(state=state.value, reason=reason, elapsed_ms=(perf_counter_ns() - injected) / 1e6))
                break
            samples.append((injected, result))
            if fault == "disconnect" and stats:
                worker_cpu.append(stats["cpu_seconds"])
    assert session.state == State.CLOSED
    if session.last_transport_stats:
        worker_cpu.append(session.last_transport_stats["cpu_seconds"])
    expected = len(samples) + len(failures)
    return dict(subjects=len(owners), successes=len(samples), failures=failures, unrun=20 - expected,
                over_two_seconds=sum(receipt.ready_ns - injected > 2e9 for injected, receipt in samples),
                phase_ms=phases(samples), controller_cpu_s=process_time() - start,
                observed_worker_cpu_s=sum(worker_cpu), worker_cpu_samples=len(worker_cpu),
                attempt_count=session.attempts, timeouts=session.timeouts, reaped_workers=session.reaped_workers,
                peak_queue=session.peak_queue, application_bytes=[receipt.application_bytes for _, receipt in samples],
                framed_bytes=[receipt.frame_bytes for _, receipt in samples])


def profile_memory():
    sim, owners = scope_fixture()
    gc.collect()
    working_before = windows_working_set()
    tracemalloc.start()
    with RSURecovery(sim, owners, trace=True) as session:
        assert session.service() == State.HEALTHY
        for iteration in range(5):
            assert timed_case(session, sim, "gap", iteration)[1] == State.RESTORED
        gc.collect()
        retained_live = tracemalloc.get_traced_memory()
        working_live = windows_working_set()
    worker_stats = session.last_transport_stats
    del session
    gc.collect()
    retained_after = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return dict(controller_traced_live=retained_live, controller_traced_after_close=retained_after,
                controller_working_set_before=working_before, controller_working_set_live=working_live,
                worker=worker_stats)


def repeated_start_failure():
    sim, owners = scope_fixture()
    with RSURecovery(sim, owners) as session, \
            patch("backend.core.rsu_recovery.LoopbackPublisher", side_effect=OSError("modeled startup failure")):
        start = perf_counter_ns()
        state = recover(session)
        assert state == State.EXHAUSTED
        return dict(state=state.value, cause=session.reason, attempts=session.attempts,
                    elapsed_ms=(perf_counter_ns() - start) / 1e6, readiness=session.ready)


def main():
    print(json.dumps(dict(platform=platform.platform(), python=platform.python_version(),
                          matched={mode: matched(mode) for mode in ("legacy", "adaptive")},
                          warm=timing("gap"), cold=timing("disconnect"), memory=profile_memory(),
                          persistent_failure=repeated_start_failure()), indent=2))


if __name__ == "__main__":
    main()
