# Stage 2B — Context-aware traffic references and preprocessing

## Scope and activation

Stage 2B adds an observational reference and transformation layer over the
[Stage 2A collector](M2_TRAFFIC_FEATURES.md), using Python's standard library.
The engine reads the existing modeled M1 drop, M2 rate/stage and collector
M3 consistency evidence. It never sends the resulting statistics back to the
policy path. No ground-truth attacker flags, scenario labels, or future
observations participate in runtime admission.

Both components default to off. Enable them from the repository root:

```python
from backend.core.engine import SimEngine
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.windows import WindowLengths

sim = SimEngine(seed=14, traffic_windows=WindowLengths(),
                baseline_settings=BaselineSettings())
for _ in range(600):
    sim.step(.1)
print(sim.preprocessed_traffic("V07"))
```

With only `traffic_windows`, Stage 2A collects and Stage 2B does not run.
Preprocessing samples the configured medium window (5 simulated seconds
by default). The observer uses the simulation clock. The [Stage 2D dashboard](M2_DASHBOARD_INTEGRATION.md)
can read a selected vehicle's latest comparison and its selected reference.
[Stage 2C structured evidence](M2_STRUCTURED_EVIDENCE.md) describes evidence and
the separate export workflow.

## Context hierarchy and freshness

- **Local.** Window width, region, RSU, associated vehicle count band, speed
  band and communication category.
- **Regional.** Window width, region and communication category.
- **Global.** Window width. It can include multiple communication categories.
  The broader reference is less specific, and its scope and contributing
  context count are reported.
- **Unavailable.** The result records insufficient, stale, overlapping, or
  invalid evidence where applicable. It emits no numerical deviation.

Count bands are sparse at 0-2, medium at 3-4 and dense at 5 or more associated
vehicles. Speed bands are slow below 5 m/s, medium from 5 to below 10 m/s,
and fast at or above 10 m/s. The communication category is the majority
outgoing category if its share is at least 60%, otherwise mixed. Empty
traffic has no category. A fallback regional profile is treated as unknown
geography. Inadequate context falls through to a broader reference.
Keeping mobility and RSU bands out of regional/global keys helps prevent
fragmentation during ordinary handovers.

Runtime checks the coarse motion context at each successful tick. A change
within the sample window suppresses comparison and admission for that window.
A changed communication category clears the admission streak. Departure
clears the cached result and appearance stability state. Per-ID contributor
quotas and recent security evidence survive departure. Simulation reset or a
mobility provider switch starts a fresh reference with the same opt-in
settings.

Each context reports retained observation and distinct-vehicle counts,
contributing context count, last update, observation age, and per-field
statistics. Defaults require at least six eligible windows and three distinct
vehicles per reference and per field. Runtime uses eligible fit samples whose
ends are at or before the evaluated window's start, within a 1e-8 second
numerical tolerance. Samples older than 180 simulation seconds are excluded.
Idle cells can retain expired rows until their next write. An expired cell
can still retain its historical upper guard until reset.

## Runtime admission

1. Sample once per medium window per source. Fit and transform use chronological,
   non-overlapping windows. The whole batch is transformed and screened before
   any candidate is admitted.
2. Require a complete, valid, untruncated sample, stable RSU context, and at
   least two consistent M3 observations in the window. Any observed rejection,
   inconsistency, repeated or older timestamp, or other safety error in that
   window clears the clean streak. Unchecked reports give no positive credit.
3. Screen actual static M1 drops and a non-NORMAL, elevated, or unobserved M2
   source. Runtime requires all three defenses enabled. Recent alerts disqualify
   the current window and the preceding window-length of history.
4. Require two consecutive clean samples in the same context. Fixed bootstrap
   ceilings are 35 outgoing packets/s and 32,768 payload bytes/s, including
   after warm-up. These coarse ceilings reflect the simulator workload.
5. Pin robust volume statistics once a context first has enough contributors.
   For outgoing pps and byte rate, a candidate must satisfy an upper
   `robust_z <= 3` against every applicable pinned local, regional and global
   reference. Later updates and staleness cannot increase the anchor. This
   also screens samples for newly encountered contexts against the global guard.
6. Store at most 96 contexts, 32 samples per context and two samples per
   vehicle per context by default. Once at its quota, a contributor can replace
   its own oldest sample. Otherwise a full cell evicts its oldest sample.
   Create broader keys first when approaching the context cap. The tracked
   roster is capped at 128 IDs, and the runtime keeps one result per active
   vehicle. Capacity and freshness parameters are validated.

A cold or rejected sample is not a malicious classification. These safeguards
can exclude legitimate bursts, sparse neighbors, or vehicles with poor safety
coverage. Coordinated or undetected traffic can still contaminate the first
anchor or stay within its envelope. Pinned anchors can also age poorly as
legitimate traffic changes. The guard and its limits are heuristics, not
validated poisoning resistance.

## Statistics and feature schema

`marsnet.m2.preprocessing.v1` reports raw values, units, transforms, context,
observation quality, truncation, missing and invalid flags, sample sufficiency,
and the chosen reference version, scope and age. Model-supported raw values
are finite, nonnegative, and within the schema's bounds. Rates and burstiness
use a generous numerical ceiling of 1e9. Payload size mean is capped at 65,535
bytes, and peer share at 1. Missing, nonfinite and invalid values become null
with flags. A malformed numeric feature prevents comparison and fitting for
that window. A missing optional field can coexist with valid fields.

| Feature | Unit | Scale for fitting | Robust scale floor |
| --- | --- | --- | ---: |
| Outgoing and incoming packet rates | packets/s | log1p | 0.25 |
| Outgoing payload rate | bytes/s | log1p | 0.25 |
| Outgoing burstiness | interarrival coefficient of variation | log1p | 0.15 |
| Outgoing maximum peer share | fraction | identity | 0.05 |
| Outgoing mean payload size | bytes | identity | 16 |
| Outgoing safety rate | packets/s | log1p | 0.25 |

Use log1p for nonnegative, skew-prone rates and burstiness so that zero stays
defined and large counts compress. Use original scale for proportions and
byte sizes. For scaled values `y`, the baseline stores:

- Mean `sum(y) / n`, population variance `sum((y - mean)^2) / n`, and standard
  deviation `sqrt(variance)`.
- Median and MAD `median(abs(y - median))`.
- Standard score `(y - mean) / std` when `std > 1e-9`, otherwise null.
- Robust score `robust_z = (y - median) / max(1.4826 * MAD, floor)`, and
  bounded signed deviation `clip(robust_z / 6, -1, 1)`.

The floors are conservative nonzero scales for sparse, constant or quantized
measurements. A zero-variance feature can still report a bounded robust
deviation. These are descriptive statistical indicators. Incoming deliveries
reflect modeled policies, and simulator ports or paths can proxy scenarios.
Any later predictive use needs explicit leakage review and an independent
evaluation split.

## Offline use and Stage 2C boundary

`prepare_observation(vehicle, stage2a_snapshot, window="medium")` constructs a
sample. Pass a chronological training-only iterable to
`fit_offline(samples, training_end=..., version=...)`. It rejects samples
datestamped beyond the cutoff and enforces basic quality, contributor,
capacity and overlap restrictions. Offline fitting assumes the caller audited
the partition and selected suitable reference contributors. It does not
implicitly apply the live policy-evidence gate.

The returned `FrozenBaseline` is immutable, contains no update method and
rejects any evaluation window beginning before the fit cutoff.
`ReferenceBank.freeze(as_of)` can also freeze runtime references. Pass either
a live bank or a frozen snapshot to read-only `transform`. The frozen result
ages relative to each row's last update. The version is a caller label,
distinct from the feature schema. There is no serialization, automatic
persistence, database change, model training, enforcement integration, or
public feature endpoint in this stage.

## Measurements

Windows Python 3.12.7, seed 14, lane_v2, adaptive trust, combined scenario,
1,200 steps of 0.1 simulated seconds and the default settings. Warm up once
per mode, then time five runs per mode with rotated execution order. Measure
only the step loop with perf_counter and compare existing status after each
run. All runs accounted for 45,865 attempted packets with identical status.

| Configuration | Median wall seconds | Extra ms per step vs. off | Relative overhead vs. off |
| --- | ---: | ---: | ---: |
| Collection and preprocessing off | 6.056 | 0 | 0% |
| Collection only | 7.002 | 0.788 | 15.6% |
| Collection and preprocessing | 7.062 | 0.839 | 16.6% |

The median difference between collection only and both components was
0.061 s, or about 0.051 ms/step and 0.9%. Trial ranges overlapped, so the small
difference should not be treated as a precise overhead estimate. Stage 2A's
earlier measurements used a separate run. No fleet scalability is inferred.

| Simulated time (s) | Cells | Sample references | Unique retained samples | Approx. reachable bytes |
| --- | ---: | ---: | ---: | ---: |
| 30 | 3 | 21 | 7 | 12,731 |
| 60 | 9 | 58 | 22 | 30,891 |
| 90 | 10 | 71 | 28 | 37,743 |
| 120 | 14 | 87 | 39 | 49,707 |

Memory estimates sum Python object sizes reachable from the reference cell
mapping, counting shared objects once. They exclude the Stage 2A collector,
cached output, process RSS, and allocator overhead. At 120 s the global
reference held 21 windows from 11 vehicles and five cells had a pinned anchor.

## Validation checkpoint

The clean starting checkout was `3334357`. Its Python baseline was 211
application/benchmark tests including six native SUMO tests, 72 original
Methodology 2 tests and 62 original Methodology 3 tests. The JavaScript baseline
was 20 tests. Both legacy and adaptive status and report hashes matched the
Stage 2A checkpoint. Integrated tests also compared all three feature
configurations in both trust modes without changing the full M2 transition
sequence, including NORMAL -> METER -> BLOCK.

Final validation passed 222 application/benchmark Python tests, including
11 new focused tests and six native SUMO tests. The original methodology
suites passed 72 and 62 tests, and JavaScript passed 20. Final suites had
zero failures and zero skips.

A separate native SUMO 1.27.1 smoke run with both components enabled collected
12 active results and observed 11 handovers in 40 simulated seconds. Browser,
larger fleet and live Linux validation were outside this checkpoint.

Stage 2B implementation is complete. [Stage 2C structured evidence](M2_STRUCTURED_EVIDENCE.md)
and the [offline dataset workflow](../research/M2_DATASET_EXPORT.md) build on
this checkpoint and can serialize a frozen training reference.
