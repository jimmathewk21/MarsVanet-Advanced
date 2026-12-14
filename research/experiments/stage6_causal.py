"""Targeted Stage 6 comparisons in the in-process simulator only."""
import argparse
from collections import Counter
import gc
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import platform
from time import perf_counter_ns, process_time
import tracemalloc
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.windows import WindowLengths
from backend.security.stage5.identity import Identity, IdentityHistory, Pose
from backend.security.stage5.runtime import Stage5
from research.experiments.stage6_joint import SETTINGS
from research.experiments.stage6_measure import regional_fixture
from research.experiments.stage6_pilot import CandidateSim
from research.synthetic_m4.scenarios import begin_scenario
from scripts.benchmark_stage5 import percentiles
from tests.unit.test_m4_live_verification import make_live

SEEDS = (81, 82)
CANDIDATES = ("reference", "joint-1", "joint-8")


def physical(seed, model, workload, stop, switches=(True, True, True), *, known_rule=False):
    settings = SETTINGS.get(model)
    if model == "shadow":
        settings = SETTINGS["reference"]
    engine = (CandidateSim if model in SETTINGS else SimEngine)(seed=seed, stage5_settings=settings)
    m1, m2, m3 = switches
    engine.set_config(dict(trust_mode="adaptive", m1_enabled=m1, m2_enabled=m2, m3_enabled=m3))
    engine.rules = [dict(rule, enabled=known_rule) if rule["id"] == "rule-example" else rule for rule in engine.rules]
    attacker = engine.attacker
    record, receive, observe = engine._record_packet, engine.receive_safety_message, Stage5.observe
    phases = {name: Counter() for name in ("baseline", "incident", "recovery")}
    tier_ticks, qualified = Counter(), Counter()
    trace, observations, policy_changes, context_changes = [], [], [], []
    update_times, scoped_times = [], []
    last_policy = last_context = None

    def phase():
        if engine.t <= 5:
            return "baseline"
        if (workload == "combined" and engine.t <= 20+1e-8 or
                workload == "moderate" and any(lo <= engine.t < hi for lo, hi in ((10, 14), (20, 24), (34, 38)))):
            return "incident"
        return "recovery"

    def track(src, dst, kind, size, delivered, reason, *args):
        cell = phases[phase()]
        if kind == "SAFETY":
            cell["safety_sent"] += 1
            cell["safety_delivered"] += int(delivered)
        elif kind == "TELEMETRY":
            cell["telemetry_sent"] += 1
            cell["telemetry_delivered"] += int(delivered)
        elif kind == "UDP_FLOOD":
            cell["flood_" + reason.lower()] += 1
            cell["flood_sent"] += 1
            cell["flood_delivered"] += int(delivered)
        if kind == "APP_DATA":
            cell["application_bytes"] += size
        return record(src, dst, kind, size, delivered, reason, *args)

    def receive_probe(source, payload):
        if source != attacker:
            return receive(source, payload)
        modified = workload == "moderate" and phase() == "incident"
        if modified:
            body = json.loads(payload)
            body["speed"] += 6.
            payload = json.dumps(body).encode()
        check = receive(source, payload)
        qualified[f"{'offset' if modified else 'ordinary'}:{check.reason if check else 'unscored'}"] += 1
        return check

    def measure(observer, source, message, previous, result, sim):
        revision = observer.revision
        start = perf_counter_ns()
        observe(observer, source, message, previous, result, sim)
        computed = perf_counter_ns()
        if observer.revision == revision:
            return
        v = sim.vehicles[source]
        row = sim.stage5_component_result(v.rsu, source)
        end = perf_counter_ns()
        assert row is not None and row.revision == observer.revision
        update_times.append(computed-start)
        scoped_times.append(end-start)
        if source == attacker:
            observations.append([round(sim.t, 3), round(row.alpha, 6), round(row.beta, 6), row.k,
                                 round(row.score, 6), round(row.confidence, 6), row.outcome])

    engine._record_packet = track
    engine.receive_safety_message = receive_probe
    cpu = process_time()
    with patch.object(Stage5, "observe", measure):
        for i in range(stop*10):
            if workload == "combined" and i == 50:
                engine.set_scenario("combined")
            if workload == "combined" and i == 200:
                engine.set_scenario("normal")
            engine.step(.1)
            v = engine.vehicles[attacker]
            m2_gate = ("DROP" if engine.t < v.blocked_until else "METER" if v.m2_stage == "METER" and
                       engine.t < v.meter_expires else "NONE") if m2 else "NONE"
            rate, m3_state = engine._m3_policy(v) if m3 else (None, "DISABLED")
            state = (m2_gate, rate, m3_state)
            tier_ticks[f"{phase()}:{m2_gate}:{rate}"] += 1
            if state != last_policy:
                policy_changes.append((round(engine.t, 3), *state))
                last_policy = state
            zone, _ = engine.trust_catalog.lookup(v.x, v.y)
            context = v.rsu, zone.zone
            if context != last_context:
                context_changes.append((round(engine.t, 3), *context))
                last_context = context
            if i % 10 == 9:
                s = engine.stage5.active.get(attacker) if engine.stage5 else None
                enforced = s.trust if model in SETTINGS and s else v.adaptive_trust
                trace.append((round(engine.t, 3), round(enforced.score, 6) if enforced else None,
                              round(enforced.confidence, 6) if enforced else None, rate, m2_gate))
    return dict(seed=seed, model=model, workload=workload, seconds=stop, switches=switches, known_rule=known_rule, traffic=phases,
                tiers=tier_ticks, policy_changes=policy_changes, context_changes=context_changes, trace=trace,
                delivered_checks=qualified, issued_candidates=observations,
                meter_exhaustion={key: engine.totals[key] for key in ("m1_meter_drops", "m2_meter_drops", "m3_meter_drops")},
                compute_us=percentiles(update_times), scoped_read_us=percentiles(scoped_times),
                cpu_seconds=round(process_time()-cpu, 5))


def semantic(seed, scenario, mode):
    sim = make_live(seed=seed, traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(),
                    evidence_settings=EvidenceSettings())
    driver = begin_scenario(sim, scenario)
    if mode != "full":
        sim.live_verification = None
    if mode == "transport":
        sim.verification_scheduler = None
    counts = Counter()
    record = sim._record_packet

    def packet(src, dst, kind, size, delivered, *rest):
        if kind == "APP_DATA":
            counts["application_offered_bytes"] += size
            counts["application_delivered_bytes"] += size*delivered
            counts["application_packets"] += 1
        if kind == "SAFETY":
            counts["safety_sent"] += 1
            counts["safety_delivered"] += int(delivered)
        return record(src, dst, kind, size, delivered, *rest)

    sim._record_packet = packet
    cpu = process_time()
    cursor = 0
    for _ in range(280 if scenario == "low_doubt" else 40):
        sim.step(.1)
        driver.advance(sim)
        if mode == "no_consumer":
            for key in driver.claim_keys[cursor:]:
                handoff = sim.application_critical_handoff(key)
                if handoff is not None:
                    sim.submit_verification_claim(handoff.observation, authority=handoff.authority)
            cursor = len(driver.claim_keys)
    live = sim.live_verification
    snapshot = live.snapshot(sim.t) if live else None
    scheduler = sim.verification_snapshot()
    return dict(seed=seed, scenario=scenario, mode=mode, counts=counts, claims=len(driver.claim_keys),
                scheduled=dict(scheduler.totals) if scheduler else {},
                pending=len(scheduler.pending) if scheduler else 0,
                outcomes=[(row.session.route.value, row.disposition) for row in live.recent_outcomes()] if live else [],
                live_counts=dict(snapshot.counters) if snapshot else {}, cpu_seconds=round(process_time()-cpu, 5))


def run(output):
    if output.exists():
        raise FileExistsError("Choose a fresh result path")
    data = dict(schema="marsnet.stage6.causal.v1", platform=platform.platform(), python=platform.python_version(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                prior_record_sha256=sha256(Path("docs/research/stage6-results/joint.json").read_bytes()).hexdigest())
    data["reconstruction"] = [physical(seed, name, "combined", 45) for seed in SEEDS for name in CANDIDATES]
    data["forwarding_ablation"] = [physical(seed, "adaptive", "combined", 45, switches, known_rule=True)
                                   for seed in SEEDS for switches in product((False, True), repeat=3)]
    data["no_rule_control"] = [physical(seed, "adaptive", "combined", 45) for seed in SEEDS]
    data["behavior"] = [physical(seed, model, "moderate", 75) for seed in SEEDS
                        for model in ("adaptive", "shadow", *CANDIDATES)]
    data["recovery"] = [physical(seed, "reference", "combined", 110, (False, m2, True))
                        for seed in SEEDS for m2 in (False, True)]
    data["semantic"] = [semantic(seed, case, mode) for seed in SEEDS
                        for case in ("active", "conflict", "independent_false", "low_doubt")
                        for mode in ("full", "no_consumer", "transport")]
    history = IdentityHistory(120)
    history.remember("fixture-old", Identity(0., "old-address", Pose(0, 0, 10, 0), .27, .5, 12., 5., 0.))
    data["identity_fixture"] = dict(
        same_identity=history.restore("fixture-old", "old-address", Pose(50, 0, 10, 0), 5, 8, 10),
        new_alias=history.restore("fixture-new", "new-address", Pose(50, 0, 10, 0), 5, 8, 10),
        stale=history.restore("fixture-old", "old-address", Pose(50, 0, 10, 0), 121, 8, 10),
    )
    data["regional_fixture"] = regional_fixture()
    gc.collect()
    tracemalloc.start()
    try:
        physical(SEEDS[0], "reference", "combined", 10)
        gc.collect()
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    data["traced_sample"] = dict(retained_bytes=retained, peak_bytes=peak, seconds=10)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, separators=(",", ":"), sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output)
