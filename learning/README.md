# Offline learning boundary

This directory is reserved for future dataset preprocessing, training,
inference, evaluation and generation of regional parameters. Stage 1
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
