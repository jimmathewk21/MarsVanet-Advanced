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
