# Offline learning boundary

This directory contains offline dataset and learning workflows. Stage 1
defines the output contract in the [adaptive trust specification](../docs/methodologies/ADAPTIVE_TRUST.md).
There are no training datasets or model weights here.

A future scheduled publisher can submit a complete, versioned JSON snapshot to
`python -m backend.storage.trust_profiles regional_profiles.json`. The
publisher validates and atomically replaces profiles. The app reads the catalog
at startup. Runtime databases belong in `data/`; governed input data and
model artifacts need separate versioning and provenance.

## Stage 2B reference fitting

Use `prepare_observation` to adapt Stage 2A snapshots and `fit_offline` with
an explicit training cutoff and reference version. Use read-only `transform`
for the later evaluation partition. A frozen reference cannot accept updates
or transform a window that overlaps its training cutoff. Keep evaluation
labels outside the fitted features. See the [Stage 2B schema and method](../docs/methodologies/M2_BASELINE_PREPROCESSING.md).

## Stage 2C research exports

Use the [dataset exporter and validator](../docs/research/M2_DATASET_EXPORT.md)
for standard-library CSV and JSONL exports. Read predictive columns from the
manifest allowlist, join labels separately and split by independent runs or
seeds. Keep held-out windows outside fitting, including windows crossing a
training cutoff. Generated simulator datasets belong in the ignored
`data/traffic_datasets/` directory. No model training runs in the simulator.

## Stage 5 feature export and learning

Stage 5 provides a bounded offline CLI and an optional portable forest loader.
The models are experimental. The repository contains no labeled Alpha, Beta
or K corpus and no fitted weights. Simulator attack schedules, M3 results,
and M4 verdicts cannot stand in for independently defined training targets.

```powershell
New-Item -ItemType Directory -Force data/stage5
python -m learning.stage5 export --run study-a --seed 14 --duration 30 --scenario normal --output data/stage5/features.jsonl
python -m learning.stage5 fit --target alpha --features data/stage5/features.jsonl --labels data/stage5/labels.jsonl --manifest data/stage5/partitions.json --output data/stage5/alpha.json
python main.py --stage5-models data/stage5/alpha.json
```

Export creates a new file and preserves missing values. A short built-in run
has no independent incident labels, so Alpha feature rows abstain on incident
rate. For regional fitting use governed regional publications with independent
support. Provide a separate labels JSONL with exactly `key` and `value` for the
selected target. Alpha is the independently justified coefficient in .01–.33.
Beta is the independently justified residual in −.05–.05 relative to the
documented deterministic candidate. K is an independently justified integer
in 1–1000. Explain the process that generated these targets before fitting.

The partition manifest has `schema: marsnet.stage5.offline.v1`,
`independent_label_source`, and a `runs` map keyed by the exported run alias.
Each run maps to `split` (`train`, `calibration`, or `test`) and acquisition
`available_utc` in Unix seconds. Acquisition intervals must be chronological.
Run, seed and region values must each be disjoint across partitions. This
deliberately requires independent regional/seed coverage beyond the sample
12-vehicle exports for conventional regional fitting. Keep input files local
and governed, and store them outside Git.

Mean absolute error against independent targets is the initial objective.
The simple baseline is the training median. The fit requires at least
12/6/6 usable rows and two runs per partition as a bounded implementation
gate. These counts do not establish adequate scientific sample size. The RF
uses a single worker, 16 trees, depth 5, and minimum leaf size 3. It fits only
the training partition. Compare on a supported calibration subset before
publication and report held-out error and coverage separately. Runtime
inference abstains outside observed training feature ranges.

Install scikit-learn only in the offline fitting environment when suitable
data exists. The simulator and runtime loader use the standard library.
K optimization scans a small bounded range of candidate bounds on the
calibration partition and reports held-out error. It has no automatic
runtime publisher. A valid, supported RF result can be staged and published
atomically as versioned JSON. A missing package, data, calibration support
or failed validation leaves the deterministic runtime available. Model files
expire after 30 days by default and are validated at server startup.
