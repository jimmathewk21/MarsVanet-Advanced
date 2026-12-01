"""Validate schema, joins, chronology, and feature allowlists without running a trial."""
import argparse
from collections import Counter
import csv
from dataclasses import fields
from itertools import zip_longest
from math import isclose
from pathlib import Path
import re

from backend.security.m2_traffic.evidence import EVIDENCE_SCHEMA, HEURISTIC_CODES, TrafficEvidence
from backend.security.m2_traffic.preprocessing import Context, FEATURES, SCHEMA as FEATURE_SCHEMA

from .dataset import (
    ARTIFACTS, ATTACKER, DATASET_SCHEMA, FEATURE_COLUMNS, KEYS, LABEL_COLUMNS, PREDICTORS,
    STEP_SECONDS, VEHICLES, VICTIM, canonical, config_dict, decode_spec, file_hash,
    label_for, prediction_columns, read_json, row_key, run_id, scenario_events, seconds, ticks,
)

HEX = re.compile(r"[0-9a-f]{64}")
EVIDENCE_ID = re.compile(r"m2-0-([1-9][0-9]*)")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def artifact(directory, name):
    path = (directory / name).resolve()
    require(path.is_relative_to(directory) and path.is_file(), f"Missing or external artifact: {name}")
    return path


def _near(value, expected):
    return type(value) in (int, float) and isclose(value, expected, rel_tol=0, abs_tol=1e-7)


def _validate_manifest(m, directory):
    require((m["dataset_schema"], m["feature_schema"], m["evidence_schema"]) ==
            (DATASET_SCHEMA, FEATURE_SCHEMA, EVIDENCE_SCHEMA), "Unsupported schema version")
    require(m["predictive_features"] == prediction_columns() and m["join_keys"] == list(KEYS),
            "Manifest predictor allowlist, feature units or join keys disagree with schema")
    spec = decode_spec(m["config"])
    software = m["software"]
    require(set(software) == {"revision", "source_sha256"}
            and (software["revision"] is None or re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", software["revision"]))
            and software["source_sha256"]
            and all(HEX.fullmatch(value) for value in software["source_sha256"].values()),
            "Invalid software provenance")
    require(m["run_id"] == run_id(spec, software) and m["config"] == config_dict(spec),
            "Run identifier and manifest configuration disagree")
    require(m["sources"] == list(VEHICLES) and m["attacker"] == ATTACKER and m["victim"] == VICTIM
            and m["scenario_events"] == scenario_events(spec)
            and m["simulated_step_seconds"] == STEP_SECONDS and m["mobility_mode"] == "builtin"
            and m["simulation_config"].get("trust_mode", "legacy") == spec.trust_mode,
            "Manifest simulation metadata is inconsistent")
    frozen = m["frozen_reference"]
    expected = set(ARTIFACTS)
    rows_by_key = None
    if spec.fit_until is not None:
        expected.add("reference.json")
        require(isinstance(frozen, dict) and frozen["artifact"] == "reference.json"
                and frozen["as_of"] == spec.fit_until
                and frozen["sha256"] == m["artifact_sha256"].get("reference.json"),
                "Frozen reference manifest mismatch")
        reference = read_json(artifact(directory, "reference.json").read_text(encoding="utf-8"))
        require(_near(reference["as_of"], spec.fit_until)
                and reference["version"] == frozen["version"] == "runtime-v1:frozen"
                and reference["max_age"] == spec.baseline.max_age,
                "Frozen reference cutoff, version or age mismatch")
        rows_by_key = {}
        for row in reference["references"]:
            key = tuple(row["key"])
            require(key not in rows_by_key and row["last_update"] <= spec.fit_until + 1e-7,
                    "Duplicate or future frozen reference row")
            rows_by_key[key] = row
    else:
        require(frozen is None, "Unexpected frozen reference")
    hashes = m["artifact_sha256"]
    require(set(hashes) == expected, "Artifact manifest is incomplete or has extra entries")
    for name in sorted(expected):
        require(file_hash(artifact(directory, name)) == hashes[name], f"Checksum mismatch: {name}")
    return spec, rows_by_key


def _csv_rows(stream, columns):
    reader = csv.DictReader(stream)
    require(reader.fieldnames == list(columns), "Unexpected CSV columns or prohibited predictive field")
    for row in reader:
        require(None not in row and all(value is not None for value in row.values()), "Malformed CSV row")
        yield row


def _check_evidence(item, key, spec, width, end, previous, frozen_rows):
    require(set(item) == {"record_id", "evidence"} and item["record_id"] == key["record_id"],
            "Evidence join mismatch")
    evidence = item["evidence"]
    require(set(evidence) == {f.name for f in fields(TrafficEvidence)}
            and evidence["vehicle"] == key["vehicle_id"]
            and evidence["window"] == "medium"
            and (evidence["evidence_schema"], evidence["feature_schema"]) == (EVIDENCE_SCHEMA, FEATURE_SCHEMA)
            and _near(evidence["time"], seconds(end)) and _near(evidence["window_end"], seconds(end))
            and _near(evidence["window_start"], seconds(end-width))
            and _near(evidence["window_seconds"], seconds(width))
            and evidence["m2_state"] in ("NORMAL", "METER", "BLOCK", "DISABLED"),
            "Evidence schema, window or mitigation state is invalid")
    identifier = EVIDENCE_ID.fullmatch(evidence["evidence_id"])
    require(identifier and int(identifier[1]) > previous, "Evidence identifiers are duplicated or unordered")
    quality = evidence["quality"]
    require(quality["observation"] in ("complete", "warming_up", "truncated", "inactive")
            and type(quality["complete"]) is bool and type(quality["truncated"]) is bool
            and type(quality["valid"]) is bool and type(quality["context_stable"]) is bool
            and quality["complete"] == (quality["observation"] == "complete")
            and quality["truncated"] == (quality["observation"] == "truncated")
            and quality["valid"] == (quality["complete"] and not quality["invalid_features"])
            and 0 <= quality["observed_seconds"] <= seconds(width) + 1e-7
            and (not quality["complete"] or _near(quality["observed_seconds"], seconds(width)))
            and _near(quality["coverage"], min(1, quality["observed_seconds"] / seconds(width))),
            "Evidence quality flags or coverage disagree")
    context = Context(**evidence["context"])
    ref = evidence["baseline"]
    available = ref["selection"] == "matched"
    require(type(quality["baseline_available"]) is bool and quality["baseline_available"] == available
            and ref["version"] == ("runtime-v1:frozen" if frozen_rows is not None else "runtime-v1"),
            "Evidence baseline availability or version mismatch")
    if available:
        require(quality["valid"] and quality["context_stable"] and ref["scope"] in ("local", "regional", "global")
                and ref["key"][0] == ref["scope"]
                and tuple(ref["key"]) in context.keys(seconds(width))
                and ref["updated_at"] <= seconds(end-width) + 1e-7
                and _near(ref["age_seconds"], evidence["time"]-ref["updated_at"])
                and ref["age_seconds"] <= spec.baseline.max_age + 1e-7
                and type(ref["sample_count"]) is int and type(ref["distinct_vehicles"]) is int
                and spec.baseline.min_samples <= ref["sample_count"] <= spec.baseline.max_samples
                and spec.baseline.min_vehicles <= ref["distinct_vehicles"] <= ref["sample_count"],
                "Baseline contradicts observation time, age or sufficiency")
        if frozen_rows is not None:
            fitted = frozen_rows.get(tuple(ref["key"]))
            require(fitted and fitted["last_update"] == ref["updated_at"]
                    and fitted["count"] == ref["sample_count"] and fitted["vehicles"] == ref["distinct_vehicles"],
                    "Evidence reference was not fitted in the training prefix")
    else:
        require(all(ref[field] is None for field in ("scope", "key", "sample_count", "distinct_vehicles",
                                                     "context_coverage", "updated_at", "age_seconds")),
                "Unavailable reference must have null measurements")
    values = evidence["features"]
    require(len(values) == len(FEATURES), "Incomplete evidence features")
    missing, invalid = [], []
    for feature, field in zip(FEATURES, values):
        raw = field["raw"]
        require(field["name"] == feature.name and field["unit"] == feature.unit
                and field["scale"] == ("log1p" if feature.log else "identity")
                and type(field["missing"]) is bool and field["missing"] == (raw is None)
                and type(field["invalid"]) is bool and (not field["invalid"] or raw is None)
                and (raw is None and field["preprocessed"] is None
                     or type(raw) in (int, float) and 0 <= raw <= feature.maximum
                     and _near(field["preprocessed"], feature.scale(raw))),
                "Evidence feature name, unit, range or missingness is invalid")
        comparable = available and raw is not None and field["baseline_sample_sufficient"]
        require(type(field["baseline_sample_sufficient"]) is bool
                and (available or not field["baseline_sample_sufficient"])
                and ((field["standardized"] is None and field["deviation"] is None) if not comparable else
                     type(field["deviation"]) in (int, float) and -1 <= field["deviation"] <= 1
                     and (field["standardized"] is None or type(field["standardized"]) in (int, float))),
                "Deviation has no sufficient evidence or exceeds bounds")
        if field["missing"]:
            missing.append(feature.name)
        if field["invalid"]:
            invalid.append(feature.name)
    require(quality["missing_features"] == missing and quality["invalid_features"] == invalid,
            "Evidence missing or invalid feature list disagrees with measurements")
    expected_heuristics = [HEURISTIC_CODES[field["name"]] for field in values
                           if field["name"] in HEURISTIC_CODES and field["deviation"] is not None
                           and field["deviation"] >= spec.evidence.deviation_threshold]
    require(evidence["heuristic_codes"] == expected_heuristics, "Evidence heuristic codes disagree")
    return evidence, int(identifier[1])


def validate_dataset(directory):
    directory = Path(directory).resolve()
    m = read_json(artifact(directory, "manifest.json").read_text(encoding="utf-8"))
    spec, frozen = _validate_manifest(m, directory)
    size = ticks(spec.windows.medium)
    schedule = ((end, vehicle) for end in spec.export_ticks() for vehicle in VEHICLES)
    labels = Counter(benign=0, attack=0, mixed=0)
    previous = 0
    with (artifact(directory, "features.csv").open(encoding="utf-8", newline="") as f,
          artifact(directory, "labels.csv").open(encoding="utf-8", newline="") as l,
          artifact(directory, "evidence.jsonl").open(encoding="utf-8") as e):
        for expected, features, label, line in zip_longest(
            schedule, _csv_rows(f, FEATURE_COLUMNS), _csv_rows(l, LABEL_COLUMNS), e,
        ):
            require(all(value is not None for value in (expected, features, label, line)),
                    "Dataset files have inconsistent row counts or cadence")
            end, vehicle = expected
            key = row_key(m["run_id"], vehicle, end, size)
            require(all(features[k] == key[k] for k in KEYS), "Duplicate or misaligned feature record key")
            expected_label = label_for(spec, vehicle, end)
            require(label == dict(key, **expected_label), "Label join or attack exposure timing mismatch")
            evidence, previous = _check_evidence(read_json(line), key, spec, size, end, previous, frozen)
            observed = {field["name"]: field["raw"] for field in evidence["features"]}
            for name in PREDICTORS:
                value = observed[name] if evidence["quality"]["valid"] else None
                require(features[name + "_missing"] == ("1" if value is None else "0")
                        and (features[name] == "" if value is None else
                             features[name] != "" and float(features[name]) == value),
                        "Predictive feature value or missingness disagrees with observations")
            labels[label["exposure"]] += 1
    total = sum(labels.values())
    require(m["record_counts"] == dict(features=total, labels=total, evidence=total)
            and m["label_counts"] == dict(labels), "Manifest record or label counts mismatch")
    return dict(run_id=m["run_id"], records=total, predictive_features=len(PREDICTORS), labels=dict(labels))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    args = parser.parse_args(argv)
    try:
        result = validate_dataset(args.dataset)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, csv.Error) as exc:
        parser.exit(2, f"Dataset invalid: {exc}\n")
    print(canonical(result))


if __name__ == "__main__":
    main()
