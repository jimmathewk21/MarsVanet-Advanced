"""Bounded, resumable Stage 6 exploratory pilot. Run with python -m."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import time
from unittest.mock import patch

from backend.core.engine import SimEngine, reputation_policy
from backend.security.stage5.evidence import Settings
from backend.security.stage5.runtime import Stage5
from research.experiments.dataset import DatasetSpec, file_hash
from research.experiments.export_features import export_dataset
from research.experiments.stage5_ablations import evaluate
from research.experiments.validate_dataset import validate_dataset
from scripts.benchmark_stage5 import percentiles

MODES = ("legacy", "adaptive", "shadow", "candidate")
SCENARIOS = ("normal", "combined")
SCHEMA = "marsnet.stage6.pilot.v1"


class CandidateSim(SimEngine):
    """Local experiment only. The application never constructs this engine."""
    def _m3_policy(self, vehicle):
        subject = self.stage5.active.get(vehicle.id) if self.stage5 else None
        if subject is None:
            return None, "PROVISIONAL"
        if subject.trust.confirmed:
            return reputation_policy(subject.trust.score)
        return None, subject.trust.classification


def measure(seed, scenario, mode):
    sim_type = CandidateSim if mode == "candidate" else SimEngine
    sim = sim_type(seed=seed, stage5_settings=Settings() if mode in ("shadow", "candidate") else None)
    sim.set_config({"trust_mode": "legacy" if mode == "legacy" else "adaptive"})
    traffic, classifications = Counter(), Counter()
    ticks, publish, trajectory = [], [], []
    first_alert = first_meter = None
    packet, observe = sim._record_packet, Stage5.observe

    def track(src, dst, kind, size, delivered, *args):
        traffic["offered_bytes"] += size
        if delivered:
            traffic["delivered_bytes"] += size
        if kind == "SAFETY":
            traffic["safety_offered"] += 1
            traffic["safety_delivered"] += int(delivered)
        return packet(src, dst, kind, size, delivered, *args)

    def measured(observer, source, message, previous, result, engine):
        start = time.perf_counter_ns()
        revision = observer.revision
        observe(observer, source, message, previous, result, engine)
        if observer.revision != revision:
            rsu = engine.vehicles[source].rsu
            if engine.stage5_component_result(rsu, source) is None:
                raise RuntimeError("Published candidate unavailable in serving scope")
            publish.append(time.perf_counter_ns()-start)

    sim._record_packet = track
    cpu = time.process_time()
    with patch.object(Stage5, "observe", measured):
        for i in range(300):
            if i == 50:
                sim.set_scenario(scenario)
            if i == 200:
                sim.set_scenario("normal")
            start = time.perf_counter_ns()
            sim.step(.1)
            ticks.append(time.perf_counter_ns()-start)
            for v in sim.vehicles.values():
                if not v.mobility_active:
                    continue
                truth = scenario == "combined" and 50 <= i < 200 and v.id == sim.attacker
                rate, state = sim._m3_policy(v)
                alert = v.m2_stage != "NORMAL" or state in ("SUSPICIOUS", "CONFIRMED_INCONSISTENT") or rate is not None
                meter = v.m2_stage != "NORMAL" or rate is not None
                classifications["tp" if truth and alert else "fn" if truth else "fp" if alert else "tn"] += 1
                classifications["benign_mitigation_ticks"] += int(meter and not truth)
                classifications["normal_source_mitigation_ticks"] += int(
                    meter and (scenario == "normal" or v.id != sim.attacker))
                if truth and first_alert is None and alert:
                    first_alert = round(sim.t-5, 3)
                if truth and first_meter is None and meter:
                    first_meter = round(sim.t-5, 3)
            if i in (49, 199, 299):
                v = sim.vehicles[sim.attacker]
                subject = sim.stage5.active.get(v.id) if sim.stage5 else None
                trust = subject.trust if mode == "candidate" and subject else v.adaptive_trust
                trajectory.append({"time": round(sim.t, 3), "score": trust.score if trust else v.reputation,
                                   "confidence": trust.confidence if trust else None,
                                   "shadow_score": subject.trust.score if subject else None})
    cpu = round(time.process_time()-cpu, 4)
    return dict(seed=seed, scenario=scenario, mode=mode, traffic=traffic, classifications=classifications,
                first_alert_seconds=first_alert, first_mitigation_seconds=first_meter,
                throughput_bps=round(traffic["delivered_bytes"]*8/30),
                trajectory=trajectory, tick_us=percentiles(ticks), eligible_to_scoped_read_us=percentiles(publish),
                cpu_seconds=cpu, verification_offers=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    dataset_root = out/"datasets"
    cases = [(seed, scenario, mode) for seed in (14, 31) for scenario in SCENARIOS for mode in MODES]
    fingerprint = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    record = out/"pilot.json"
    if record.exists():
        report = json.loads(record.read_text(encoding="utf-8"))
        if report["runner_sha256"] != fingerprint:
            raise ValueError("Use a new output directory after changing the runner")
    else:
        report = dict(schema=SCHEMA, runner_sha256=fingerprint, python=platform.python_version(),
                      platform=platform.platform(), datasets={}, enforcement={}, ablations={})

    def save():
        staging = record.with_suffix(".tmp")
        staging.write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False)+"\n", encoding="utf-8")
        staging.replace(record)

    for seed, scenario, mobility in ((41, "normal", "lane_v2"), (42, "combined", "lane_v2"),
                                    (43, "normal", "legacy"), (44, "combined", "legacy")):
        name = f"{seed}-{scenario}-{mobility}"
        path = dataset_root/name
        if not path.exists():
            start, end = (10, 25) if scenario == "combined" else (None, None)
            export_dataset(DatasetSpec(seed=seed, scenario=scenario, mobility=mobility, attack_start=start,
                                       attack_end=end, fit_until=5), path)
        validate_dataset(path)
        manifest = json.loads((path/"manifest.json").read_text(encoding="utf-8"))
        report["datasets"][name] = {key: manifest[key] for key in (
            "run_id", "software", "config", "record_counts", "label_counts", "artifact_sha256")}
        report["datasets"][name]["manifest_sha256"] = file_hash(path/"manifest.json")
        save()
    for seed, scenario, mode in cases:
        key = f"{seed}-{scenario}-{mode}"
        if key not in report["enforcement"]:
            report["enforcement"][key] = measure(seed, scenario, mode)
            save()
    for seed in (14, 31):
        for scenario in SCENARIOS:
            key = f"{seed}-{scenario}"
            if key not in report["ablations"]:
                report["ablations"][key] = evaluate(seed=seed, scenario=scenario)
                save()
    for seed in (14, 31):
        for scenario in SCENARIOS:
            cells = report["enforcement"]
            a, b = (cells[f"{seed}-{scenario}-{mode}"] for mode in ("adaptive", "shadow"))
            assert a["traffic"] == b["traffic"] and a["classifications"] == b["classifications"]
    print(record)


if __name__ == "__main__":
    main()
