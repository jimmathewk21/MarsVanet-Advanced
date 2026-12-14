"""Offline Stage 5 feature export, split validation, RF fitting and K search."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile

from backend.core.engine import SimEngine
from backend.security.stage5.evidence import Settings, number
from backend.security.stage5.models import FEATURES, MAX_DEPTH, MAX_TREES, MODEL_SCHEMA, TARGETS, load_models

PARTITIONS = ("train", "calibration", "test")
SCHEMA = "marsnet.stage5.offline.v1"
K_FEATURES = ("long_stability",)
MAX_ROWS = 50000


def rows(path):
    with Path(path).open(encoding="utf-8") as source:
        for i, row in enumerate(iter(lambda: source.readline(16385), "")):
            if i >= MAX_ROWS or len(row) > 16384:
                raise ValueError("Stage 5 input exceeds the bounded workload")
            item = json.loads(row)
            if type(item) is not dict or not isinstance(item.get("key"), str) or not 0 < len(item["key"]) <= 256:
                raise ValueError("Expected a keyed JSON object on each line")
            yield item


def export_features(output, *, run, seed, duration, scenario):
    if not run or len(run) > 64 or not number(duration, 5, 120):
        raise ValueError("Expected a run alias and 5–120 simulated seconds")
    sim = SimEngine(seed=seed, stage5_settings=Settings())
    sim.set_config({"trust_mode": "adaptive"})
    sim.set_scenario(scenario)
    stage5 = sim.stage5
    seen = {}
    count = 0
    with Path(output).open("x", encoding="utf-8") as sink:
        def write(target, region, stamp, subject, features):
            nonlocal count
            row = dict(schema=SCHEMA, key=f"{run}:{target}:{region}:{subject}:{count}",
                       target=target, run=run, seed=seed, region=region, observed_seconds=stamp,
                       features=features)
            sink.write(json.dumps(row, allow_nan=False, separators=(",", ":"))+"\n")
            count += 1

        for tick in range(round(duration*10)):
            sim.step(.1)
            if tick % 10 != 9:
                continue
            for region, cell in stage5.regions.cells.items():
                pub = cell.published
                if pub is not None and seen.get(region) != pub.revision:
                    seen[region] = pub.revision
                    write("alpha", region, pub.observed_at, 0, dict(zip(FEATURES["alpha"],
                          (pub.rate_per_1000_hours if pub.incident_weight else None, pub.exposure_hours))))
            for subject in stage5.active.values():
                if subject.rsu is None or subject.region is None or subject.region != subject.pending_zone:
                    continue
                long, _ = subject.routine.statistics(sim.t, stage5.settings)
                write("beta", subject.region, sim.t, subject.episode,
                      dict(zip(FEATURES["beta"], (long.stability, long.coverage, long.valid))))
                write("k", subject.region, sim.t, subject.episode, {"long_stability": long.stability})
    return count


def split_dataset(features, labels, manifest, target):
    columns = FEATURES.get(target, K_FEATURES)
    bounds = TARGETS.get(target, (1, 1000))
    if (type(manifest) is not dict or manifest.get("schema") != SCHEMA
            or type(manifest.get("runs")) is not dict
            or not isinstance(manifest.get("independent_label_source"), str)
            or not manifest["independent_label_source"].strip()):
        raise ValueError("Manifest must identify independent labels and chronological run partitions")
    runs = manifest["runs"]
    by_partition, order = defaultdict(list), defaultdict(set)
    for run, allocation in runs.items():
        if not isinstance(run, str) or type(allocation) is not dict or allocation.get("split") not in PARTITIONS:
            raise ValueError("Invalid run partition")
        timestamp = allocation.get("available_utc")
        if not number(timestamp, 0, 2**53-1):
            raise ValueError("Partition manifest requires acquisition time for each run")
        order[allocation["split"]].add(timestamp)
    if any(not order[p] for p in PARTITIONS) or any(
            max(order[a]) >= min(order[b]) for a, b in zip(PARTITIONS, PARTITIONS[1:])):
        raise ValueError("Train, calibration, and test must have disjoint chronological acquisition times")
    groups, used, labeled = {}, set(), {}
    for label in labels:
        if label["key"] in labeled or set(label) != {"key", "value"}:
            raise ValueError("Labels must be separately keyed, unique numeric targets")
        labeled[label["key"]] = label["value"]
    missing = 0
    available = set()
    for row in features:
        if row.get("target") != target:
            continue
        key = row["key"]
        if (key in used or row.get("schema") != SCHEMA or row.get("run") not in runs
                or type(row.get("seed")) is not int or not isinstance(row.get("region"), str)
                or not row["region"] or type(row.get("features")) is not dict
                or row["features"].keys() != set(columns)):
            raise ValueError("Invalid feature row or unknown run")
        used.add(key)
        p = runs[row["run"]]["split"]
        for name in ("run", "seed", "region"):
            group = (name, row[name])
            if group in groups and groups[group] != p:
                raise ValueError(f"{name} group overlaps offline partitions")
            groups[group] = p
        y = labeled.get(key)
        if key not in labeled:
            missing += 1
            continue
        if not number(y, *bounds) or (target == "k" and type(y) is not int):
            raise ValueError("Label does not match the bounded independently defined target")
        x = tuple(row["features"][name] for name in columns)
        if any(v is None for v in x):
            missing += 1
            continue
        if not all(number(v, 0, 1e12 if target == "alpha" else 1.) for v in x):
            raise ValueError("Feature falls outside the typed allowlist range")
        available.add((p, row["run"]))
        by_partition[p].append((x, y))
    if set(labeled)-used:
        raise ValueError("Unmatched label keys for this target")
    return by_partition, available, missing


def mae(data, predict):
    return sum(abs(predict(x)-y) for x, y in data)/len(data)


def fit_target(dataset, groups, target, *, seed):
    counts = {p: len(dataset[p]) for p in PARTITIONS}
    if any(counts[p] < minimum or sum(split == p for split, _ in groups) < 2
           for p, minimum in zip(PARTITIONS, (12, 6, 6))):
        return {"status": "UNAVAILABLE_INSUFFICIENT_DATA", "rows": counts}, None
    train, calibration, test = (dataset[p] for p in PARTITIONS)
    center = median(y for _, y in train)
    baseline = lambda _: center
    result = dict(rows=counts, baseline_calibration_mae=mae(calibration, baseline),
                  baseline_test_mae=mae(test, baseline))
    if target == "k":
        def candidate(x, low, high):
            return round(low+(high-low)*(1-x[0]))
        _, low, high = min((mae(calibration, lambda x: candidate(x, low, high)), low, high)
                           for low in (1, 3, 5, 8) for high in (5, 10, 20, 50) if low <= high)
        predict = lambda x: candidate(x, low, high)
        error = mae(calibration, predict)
        return dict(result, status="K_CANDIDATE_EVALUATED", k_min=low, k_max=high,
                    calibration_mae=error, test_mae=mae(test, predict)), None
    try:
        from sklearn.ensemble import RandomForestRegressor
    except ImportError:
        return dict(result, status="UNAVAILABLE_OFFLINE_SKLEARN"), None
    learner = RandomForestRegressor(n_estimators=MAX_TREES, max_depth=MAX_DEPTH, min_samples_leaf=3,
                                    random_state=seed, n_jobs=1)
    learner.fit([x for x, _ in train], [y for _, y in train])
    predict = lambda x: float(learner.predict([x])[0])
    ranges = [[min(x[i] for x, _ in train), max(x[i] for x, _ in train)] for i in range(len(FEATURES[target]))]
    supported = lambda data: [(x, y) for x, y in data if all(low <= v <= high for v, (low, high) in zip(x, ranges))]
    eligible_calibration, eligible_test = supported(calibration), supported(test)
    result.update(calibration_coverage=len(eligible_calibration)/len(calibration),
                  test_coverage=len(eligible_test)/len(test))
    if len(eligible_calibration) < 6:
        return dict(result, status="UNAVAILABLE_CALIBRATION_SUPPORT"), None
    error = mae(eligible_calibration, predict)
    control = mae(eligible_calibration, baseline)
    result.update(calibration_mae=error, baseline_supported_calibration_mae=control,
                  test_mae=mae(eligible_test, predict) if eligible_test else None,
                  baseline_supported_test_mae=mae(eligible_test, baseline) if eligible_test else None)
    if error >= control:
        return dict(result, status="UNAVAILABLE_CALIBRATION_GATE"), None
    trees = []
    for estimator in learner.estimators_:
        tree = estimator.tree_
        trees.append([
            [-1, min(TARGETS[target][1], max(TARGETS[target][0], float(tree.value[i][0][0]))), None, None]
            if tree.children_left[i] == -1 else
            [int(tree.feature[i]), float(tree.threshold[i]), int(tree.children_left[i]), int(tree.children_right[i])]
            for i in range(tree.node_count)
        ])
    return dict(result, status="MODEL_AVAILABLE"), dict(features=list(FEATURES[target]), ranges=ranges, trees=trees)


def publish(path, models, metadata):
    path = Path(path)
    now = int(datetime.now(timezone.utc).timestamp())
    provenance = json.dumps(metadata, sort_keys=True)
    version = sha256(json.dumps(models, sort_keys=True).encode()).hexdigest()[:20]
    contents = dict(schema=MODEL_SCHEMA, version=version, provenance=provenance, created_utc=now,
                    expires_utc=now+30*86400, models=models)
    # Stage in the output directory. Validate before replacing the previous generation.
    with NamedTemporaryFile(dir=path.parent, suffix=".json.tmp", delete=False) as tmp:
        staging = Path(tmp.name)
        tmp.write(json.dumps(contents, separators=(",", ":"), allow_nan=False).encode())
    try:
        load_models(staging, now=now)
        staging.replace(path)
    finally:
        staging.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export")
    export.add_argument("--output", required=True)
    export.add_argument("--run", required=True)
    export.add_argument("--seed", type=int, default=14)
    export.add_argument("--duration", type=float, default=30)
    export.add_argument("--scenario", choices=("normal", "flood", "misinformation", "combined"), default="normal")
    fit = commands.add_parser("fit")
    fit.add_argument("--features", required=True)
    fit.add_argument("--labels", required=True)
    fit.add_argument("--manifest", required=True)
    fit.add_argument("--target", choices=(*FEATURES, "k"), required=True)
    fit.add_argument("--seed", type=int, default=14)
    fit.add_argument("--output")
    args = parser.parse_args(argv)
    if args.command == "export":
        print(json.dumps({"rows": export_features(args.output, run=args.run, seed=args.seed,
                                                  duration=args.duration, scenario=args.scenario)}))
        return
    with Path(args.manifest).open(encoding="utf-8") as source:
        manifest_text = source.read(262145)
    if len(manifest_text) > 262144:
        parser.error("Partition manifest exceeds the byte limit")
    manifest = json.loads(manifest_text)
    data, groups, missing = split_dataset(rows(args.features), rows(args.labels), manifest, args.target)
    report, model = fit_target(data, groups, args.target, seed=args.seed)
    if model is not None and args.output:
        publish(args.output, {args.target: model}, dict(independent_label_source=manifest["independent_label_source"],
                seed=args.seed, target=args.target, rows=report["rows"]))
    print(json.dumps(dict(report, missing=missing, target=args.target)))


if __name__ == "__main__":
    main()
