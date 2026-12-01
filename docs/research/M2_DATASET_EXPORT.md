# Stage 2C M2 dataset export

The exporter runs the standard simulator offline and writes causal medium
window observations with separate, schedule-derived evaluation labels. It
uses the Python standard library and the repository's existing engine. Use
the project Python environment from the repository root. Generated datasets represent
software-modeled traffic for research and testing.

## Generate and validate

```powershell
python -m research.experiments.export_features --output data/traffic_datasets/stage2c-normal --seed 14 --scenario normal --duration 30
python -m research.experiments.export_features --output data/traffic_datasets/stage2c-combined --seed 14 --scenario combined --duration 55 --attack-start 32 --attack-end 48 --fit-until 30
python -m research.experiments.validate_dataset data/traffic_datasets/stage2c-normal
python -m research.experiments.validate_dataset data/traffic_datasets/stage2c-combined
```

Use a new output directory each time. Inside the repository only children of
the ignored `data/traffic_datasets/` directory are allowed. A failed export
can leave an incomplete directory without a manifest. Use a fresh destination
for a retry.

Supported scenarios are `normal`, `flood`, `misinformation` and `combined`.
The fixed roles are V07 and V02 (selected attack source and target). The
default seed is 14, mobility is built-in `lane_v2`, and trust is adaptive.
Use `--mobility legacy` or `--trust-mode legacy` to change them. The default
windows are 1, 5 and 30 simulated seconds. Override with
`--windows SHORT MEDIUM LONG`; `--sample-every` defaults to the medium
width and must be a positive multiple of it. Times align to the 0.1 second
engine step; duration is capped at 3,600 seconds. Without explicit attack
bounds, a non-normal scenario starts after the fit cutoff (if set) or at 0
and ends at the run duration. `--baseline-settings` takes a JSON file
containing overrides for
[`BaselineSettings`](../../backend/security/m2_traffic/baseline.py).
`--deviation-threshold` configures the diagnostic heuristic. Use `--help`
for the full option list.

## Files and prediction allowlist

| File | Use |
| --- | --- |
| `features.csv` | Default prediction inputs with explicit missingness and join metadata. |
| `labels.csv` | Scheduled simulator exposure for evaluation. |
| `evidence.jsonl` | Diagnostic [structured evidence](../methodologies/M2_STRUCTURED_EVIDENCE.md) including current M2 stage and contextual baseline comparisons. |
| `manifest.json` | Schema versions, scenario events, fixed roles, seed, mobility, effective engine settings, run ID, collection and fit configuration, source revision and SHA-256 hashes, counts, feature units and artifact checksums. |
| `reference.json` | Optional frozen reference rows with cutoff, version and checksum recorded in the manifest. |

| Predictor | Unit |
| --- | --- |
| `outgoing_pps` | packets/s |
| `outgoing_Bps` | bytes/s |
| `outgoing_burstiness` | coefficient of variation |
| `outgoing_peer_share` | fraction |
| `outgoing_mean_size` | bytes |

Each predictor has a corresponding `_missing` column (1 for blank and 0
for observed). Incomplete or invalid windows are masked in the predictor
file. Use only these five measurements and the corresponding five flags
as default inputs. Incoming delivery, traffic categories, safety-specific
rates, trust, detector state, baselines and heuristic decisions remain
outside the allowlist. Outgoing traffic volume and packet shape may still
reflect how this simulator implements its scenarios.

Join the two CSVs by `record_id` and check
`run_id,vehicle_id,window_start,window_end` agree. The JSONL envelope also
carries `record_id`. The run ID is derived from a canonical configuration
and software identity. Record IDs add vehicle identity and integer end tick.
Keys, timestamps, seed and scenario metadata stay out of default prediction.
Artifacts are ordered by window end and vehicle ID, with deterministic LF
and UTF-8 output. Equivalent runs at the same revision, source bytes and
software environment produce equivalent data. The source digests identify
local source changes even when Git revision stays the same. Cross-version
or cross-platform byte equality has not been established.

## Label timing and partition design

Windows and attack schedules use `(start, end]`. A fully exposed V07 window
is labeled `attack`. A partial overlap is `mixed`, with duration recorded in
`attack_overlap_seconds`. Other sources and the remainder of V07's windows
are `benign`. The rows describe schedule exposure, which need not produce an
attack packet in every exposed window. Detector decisions and post-window
traffic do not determine the label. Use `mixed` separately or publish a rule
for excluding it.

Group by independent runs and seeds before splitting. Group alternate
configurations of the same seed together where they reuse trajectories or
traffic. Prefer whole-run splits over random rows. Vehicle splits within
one run share mobility interactions, traffic and possibly baseline
contributors. For time splits, discard windows crossing the partition and
leave an embargo at least as long as the longest window used by the
analysis. Fit all data transforms on the training partition only.

`--fit-until` takes a positive multiple of the medium width, at or before
attack onset. It uses only Stage 2B-eligible observations in the benign
prefix, freezes the reference at the cutoff, and exports only windows
starting at or after it. Later observations never refit those rows. A short
fit or a context change can leave the frozen reference insufficient or
stale. A same-run prefix is a temporal split with shared vehicles and
environment. For independent evaluation, fit with audited training-only
runs and keep validation and test runs out of fitting. This CLI does not
import an externally trained reference. The default online reference is
diagnostic; it evolves throughout the run.

The validator checks schema, hashes, units, exact CSV headers, expected
row counts/order, unique joined keys, missingness, finite values, evidence
timing and declared reference cutoff and label schedule. It is a consistency
check for these files and cannot independently establish measurement accuracy
or real-world threat labels.

## Verified synthetic exports

On Windows with Python 3.12.7, the two commands above generated 132
validated records. Each record has five predictors and five missingness
flags. Both runs used seed 14, so they illustrate the format and must stay
in the same seed group if used in a study.

| Run | Records | Benign | Attack | Mixed |
| --- | ---: | ---: | ---: | ---: |
| Normal, 30 s | 72 | 72 | 0 | 0 |
| Combined, 55 s with 30 s fit cutoff | 60 | 56 | 2 | 2 |

The frozen fit retained three context rows. Its SHA-256 is
`a8e46bce4360b4dbe0d39db52cdfce34459a9c1562d6c3bfbff4ae85369cf0f9`.

## 120-second benchmark

Windows Python 3.12.7, seed 14, built-in `lane_v2`, adaptive trust, combined
scenario throughout, default 1/5/30 s windows, and 1,200 steps of 0.1 s.
Each mode had one warm-up and five timed trials in rotated order. All trials
ended with identical simulator status and reports, including 45,865
attempted packets. The export case produced 288 rows and 810,493 bytes
across its four artifacts.

| Mode | Median wall seconds | Trial range (s) | Median increase from previous (s) |
| --- | ---: | ---: | ---: |
| Collection and preprocessing off | 8.069 | 7.564-8.224 | 0 |
| Collection only | 9.633 | 9.338-10.767 | 1.564 |
| Collection and preprocessing | 10.008 | 9.781-10.474 | 0.375 |
| Add structured evidence | 10.014 | 9.931-10.249 | 0.006 |
| Full offline export | 10.408 | 9.865-10.514 | 0.394 |

The first four rows time the step loop. Full export includes engine setup,
sampling, buffered output, flush/close and artifact/source hashing. In that
mode, the observed medians were 10.107 s inside engine steps and 0.106 s
(range 0.103-0.109 s) for row serialization and buffered writes. The median
elapsed time outside engine steps was 0.301 s. This does not isolate physical
disk latency. The small evidence increment falls within trial variation.
Stage 2B separately reported 6.056/7.002/7.062 s for its first three modes.
Compare the modes within each measurement campaign. These observations
describe one seed, workload and fleet size.

| Simulated seconds | Retained evidence records | Approx. reachable bytes |
| --- | ---: | ---: |
| 30 | 12 | 24,025 |
| 60 | 12 | 27,358 |
| 90 | 12 | 25,111 |
| 120 | 12 | 24,970 |

The memory estimate sums Python sizes reachable from the latest-evidence
mapping, counting shared objects once. It excludes the collector, reference
bank, interpreter overhead and process RSS. The panel and HTTP responses
do not serialize this store. Neither the measurement nor the tests establish
large-fleet performance or real-network enforcement.
