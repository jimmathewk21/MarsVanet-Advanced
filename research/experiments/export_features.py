"""Export deterministic observations and separate simulated evaluation labels."""
import argparse
from collections import Counter
import csv
from dataclasses import asdict
from pathlib import Path
import subprocess

from backend.core.engine import SimEngine
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EVIDENCE_SCHEMA, EvidenceSettings
from backend.security.m2_traffic.preprocessing import SCHEMA as FEATURE_SCHEMA
from backend.security.m2_traffic.windows import WindowLengths
from research.paths import ROOT

from .dataset import (
    ARTIFACTS, ATTACKER, DATASET_SCHEMA, FEATURE_COLUMNS, LABEL_COLUMNS, PREDICTORS,
    SCENARIOS, STEP_SECONDS, VEHICLES, VICTIM, DatasetSpec, canonical, config_dict,
    file_hash, label_for, prediction_columns, read_json, row_key, run_id, scenario_events,
    seconds, ticks,
)
from .run_experiments import source_manifest

DATASET_DIR = ROOT / "data" / "traffic_datasets"


def software_identity():
    hashes = source_manifest()
    for name in ("dataset.py", "export_features.py", "validate_dataset.py"):
        path = Path(__file__).with_name(name)
        hashes[path.relative_to(ROOT).as_posix()] = file_hash(path)
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                capture_output=True, check=True, timeout=5)
        commit = result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        commit = None
    return dict(revision=commit, source_sha256=hashes)


def _write_observation(feature_csv, label_csv, evidence_file, key, evidence, label):
    fields = {field.name: field for field in evidence.features}
    features = key.copy()
    for name in PREDICTORS:
        value = fields[name].raw if evidence.quality.complete and evidence.quality.valid else None
        features[name] = value
        features[name + "_missing"] = int(value is None)
    feature_csv.writerow(features)
    label_csv.writerow(dict(key, **label))
    evidence_file.write(canonical(dict(record_id=key["record_id"], evidence=asdict(evidence))) + "\n")


def run_engine(spec):
    """The exporter runs the standard engine and annotates its schedule externally."""
    return SimEngine(seed=spec.seed, mobility_model=spec.mobility,
                     traffic_windows=spec.windows, baseline_settings=spec.baseline,
                     evidence_settings=spec.evidence)


def export_dataset(spec, output):
    output = Path(output).resolve()
    if output.is_relative_to(ROOT) and (output == DATASET_DIR or not output.is_relative_to(DATASET_DIR)):
        raise ValueError(f"In-repository exports require a new directory under {DATASET_DIR}")
    software = software_identity()
    identifier = run_id(spec, software)
    simulator = run_engine(spec)
    if spec.trust_mode == "adaptive":
        simulator.set_config({"trust_mode": spec.trust_mode})
    if tuple(sorted(simulator.vehicles)) != VEHICLES:
        raise ValueError("Dataset schema expects the original twelve simulator vehicles")
    output.mkdir(parents=True, exist_ok=False)
    start = ticks(spec.attack_start) if spec.attack_start is not None else None
    finish = ticks(spec.attack_end) if spec.attack_end is not None else None
    scheduled = set(spec.export_ticks())
    width = ticks(spec.windows.medium)
    counts = Counter(benign=0, attack=0, mixed=0)
    frozen = None
    with ((output / "features.csv").open("x", encoding="utf-8", newline="") as f,
          (output / "labels.csv").open("x", encoding="utf-8", newline="") as l,
          (output / "evidence.jsonl").open("x", encoding="utf-8", newline="\n") as e):
        features = csv.DictWriter(f, fieldnames=FEATURE_COLUMNS, lineterminator="\n")
        labels = csv.DictWriter(l, fieldnames=LABEL_COLUMNS, lineterminator="\n")
        features.writeheader()
        labels.writeheader()
        for tick in range(1, ticks(spec.duration) + 1):
            if start is not None and tick == start+1:
                simulator.set_scenario(spec.scenario, attacker=ATTACKER, victim=VICTIM)
            if finish is not None and tick == finish+1:
                simulator.set_scenario("normal")
            simulator.step(STEP_SECONDS)
            if spec.fit_until is not None and tick == spec.fit_tick:
                frozen = simulator.freeze_traffic_reference()
            if tick not in scheduled:
                continue
            for vehicle in VEHICLES:
                evidence = simulator.latest_traffic_evidence(vehicle)
                if evidence is None or abs(evidence.time - seconds(tick)) > 1e-7:
                    raise RuntimeError(f"Missing scheduled evidence for {vehicle} at step {tick}")
                label = label_for(spec, vehicle, tick)
                _write_observation(features, labels, e, row_key(identifier, vehicle, tick, width),
                                   evidence, label)
                counts[label["exposure"]] += 1
    artifact_paths = list(ARTIFACTS)
    reference = None
    if frozen is not None:
        artifact_paths.append("reference.json")
        with (output / "reference.json").open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(canonical(asdict(frozen)) + "\n")
        reference = dict(artifact="reference.json", as_of=spec.fit_until, version=frozen.version,
                         sha256=file_hash(output / "reference.json"))
    total = sum(counts.values())
    manifest = dict(
        dataset_schema=DATASET_SCHEMA, evidence_schema=EVIDENCE_SCHEMA, feature_schema=FEATURE_SCHEMA,
        run_id=identifier, software=software, config=config_dict(spec), simulation_config=simulator.config,
        mobility_mode="builtin", simulated_step_seconds=STEP_SECONDS, sources=list(VEHICLES),
        attacker=ATTACKER, victim=VICTIM, scenario_events=scenario_events(spec),
        predictive_features=prediction_columns(), join_keys=list(FEATURE_COLUMNS[:5]),
        record_counts=dict(features=total, labels=total, evidence=total), label_counts=dict(counts),
        frozen_reference=reference,
        artifact_sha256={path: file_hash(output/path) for path in artifact_paths},
    )
    with (output / "manifest.json").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(canonical(manifest) + "\n")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=14)
    parser.add_argument("--scenario", choices=SCENARIOS, default="normal")
    parser.add_argument("--duration", type=float, default=30)
    parser.add_argument("--attack-start", type=float)
    parser.add_argument("--attack-end", type=float)
    parser.add_argument("--windows", nargs=3, type=float, default=(1, 5, 30), metavar=("SHORT", "MEDIUM", "LONG"))
    parser.add_argument("--sample-every", type=float)
    parser.add_argument("--mobility", choices=("legacy", "lane_v2"), default="lane_v2")
    parser.add_argument("--trust-mode", choices=("legacy", "adaptive"), default="adaptive")
    parser.add_argument("--fit-until", type=float)
    parser.add_argument("--baseline-settings", type=Path, help="JSON object of BaselineSettings overrides")
    parser.add_argument("--deviation-threshold", type=float, default=.5)
    args = parser.parse_args(argv)
    try:
        settings = (read_json(args.baseline_settings.read_text(encoding="utf-8"))
                    if args.baseline_settings else {})
        onset, finish = args.attack_start, args.attack_end
        if args.scenario != "normal":
            onset = (args.fit_until or 0) if onset is None else onset
            finish = args.duration if finish is None else finish
        spec = DatasetSpec(
            seed=args.seed, scenario=args.scenario, duration=args.duration,
            attack_start=onset, attack_end=finish, windows=WindowLengths(*args.windows),
            sample_every=args.windows[1] if args.sample_every is None else args.sample_every,
            mobility=args.mobility, trust_mode=args.trust_mode, fit_until=args.fit_until,
            baseline=BaselineSettings(**settings), evidence=EvidenceSettings(args.deviation_threshold),
        )
        manifest = export_dataset(spec, args.output)
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        parser.exit(2, f"Export failed: {exc}\n")
    print(canonical(dict(run_id=manifest["run_id"], records=manifest["record_counts"],
                         labels=manifest["label_counts"])))


if __name__ == "__main__":
    main()
