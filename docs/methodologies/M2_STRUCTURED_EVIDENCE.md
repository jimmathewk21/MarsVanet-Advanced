# Stage 2C M2 structured evidence

M2 evidence is an opt-in observation of the existing simulator. It uses the
[Stage 2A collector](M2_TRAFFIC_FEATURES.md) and
[Stage 2B baselines](M2_BASELINE_PREPROCESSING.md) without changing their
admission rules or the detector. M3 reputation, confidence, recovery and
enforcement do not consume it. The [Stage 2D dashboard](M2_DASHBOARD_INTEGRATION.md)
can request a selected vehicle's current evidence with an explicit HTTP opt-in.

## Read the latest evidence

Run from the repository root using the project Python environment.

```python
from backend.core.engine import SimEngine
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.windows import WindowLengths

sim = SimEngine(
    seed=14,
    traffic_windows=WindowLengths(short=1, medium=5, long=30),
    baseline_settings=BaselineSettings(),
    evidence_settings=EvidenceSettings(deviation_threshold=.5),
)
for _ in range(50):
    sim.step(.1)
item = sim.latest_traffic_evidence("V07", window="medium")
if item is not None:
    packet_rate = next(field for field in item.features if field.name == "outgoing_pps")
    print(item.evidence_id, item.window_end, packet_rate.raw, packet_rate.unit, item.reason_codes)
```

The call returns frozen dataclasses with nested immutable values. The only
supported evidence window is the configured medium window. The shorter and
longer collector windows remain available through `traffic_snapshot`.
The store holds at most one evidence record per active vehicle. Records are
invalidated on observed departure, RSU or regional change, and no longer
returned once their age exceeds one medium window. A reappearing vehicle
must acquire a new observation. If a window spans an association or context
transition, the Stage 2B comparison can be unavailable even though raw
measurements remain. Reset and mobility-provider changes clear the store and
advance its evidence ID generation. No data is retained per historical
vehicle lifecycle. Changes entirely between two observations cannot be
reconstructed.

## Evidence schema

`marsnet.m2.evidence.v1` carries the underlying feature schema
`marsnet.m2.preprocessing.v1`. The following is an abbreviated record from the normal seed-14 export.
Times and rates are rounded here for readability. Stage 2B had no eligible
comparison for the window because its context changed.

```json
{
  "evidence_id": "m2-0-7",
  "evidence_schema": "marsnet.m2.evidence.v1",
  "feature_schema": "marsnet.m2.preprocessing.v1",
  "vehicle": "V07",
  "window": "medium",
  "time": 5.0,
  "window_start": 0.0,
  "window_end": 5.0,
  "window_seconds": 5.0,
  "m2_state": "NORMAL",
  "quality": {"complete": true, "observed_seconds": 5.0, "baseline_available": false},
  "baseline": {"selection": "context_transition", "scope": null},
  "features": [{"name": "outgoing_pps", "raw": 5.2, "unit": "packets/s", "deviation": null}],
  "reason_codes": ["CONTEXT_TRANSITION"],
  "heuristic_codes": []
}
```

| Field | Meaning |
| --- | --- |
| `evidence_id` | Run-local generation and sequence. Offline records also have a separate deterministic join key. |
| `context` | Region, RSU, density band, mobility band and observed traffic category. Unknowns are null. |
| `features` | Seven measurements from Stage 2B, with raw value, unit, transformation and transformed value. A comparable reference can provide a standardized score and bounded deviation in [-1, 1]. Per-feature flags record missingness, invalid input and reference sample sufficiency. |
| `baseline` | Reference version, selection outcome, scope/key, sample and distinct-vehicle counts, context coverage, update time and age. Counts and age are null when no reference was selected. |
| `quality` | Observation status, measured seconds, coverage fraction, complete/truncated/valid flags, context stability, reference availability and the names of missing or invalid features. |
| `m2_state` | The existing controller state at the end of the observation, including `DISABLED` if configured. |

Times use simulated seconds. `window_seconds` is the requested width and
`quality.observed_seconds` is actual observed coverage. Zero is a measured
value. Missing or invalid observations use null. For a constant reference
pool, a bounded comparison may be available without a standardized score.
Reference selection follows Stage 2B local, regional and global eligibility.
Freshness uses simulation time at observation and the configured maximum
age (180 seconds by default).

## Reason codes

`reason_codes` identifies observation/selection conditions.
`INCOMPLETE_OBSERVATION`, `COLD_START`, `TRUNCATED_WINDOW`,
`INVALID_MEASUREMENTS` and `MISSING_FEATURES` describe the measurements.
`INSUFFICIENT_BASELINE`, `STALE_REFERENCE`, `OVERLAPS_FIT_PERIOD`,
`CONTEXT_TRANSITION`, `REGIONAL_BASELINE_FALLBACK` and
`GLOBAL_BASELINE_FALLBACK` describe reference selection. The structured
fields are the authoritative description when several dimensions differ.

`heuristic_codes` uses the signed bounded deviations. A positive score at
or above `EvidenceSettings.deviation_threshold` (default 0.50) can produce
`ELEVATED_PACKET_RATE`, `ELEVATED_BYTE_RATE`, `UNUSUAL_BURSTINESS` or
`DESTINATION_CONCENTRATION` for that corresponding feature. This threshold
has no effect on detection or mitigation. No aggregate confidence,
maliciousness probability or trust adjustment is computed. An empty
heuristic list can mean there was no usable comparison.

The [dataset workflow](../research/M2_DATASET_EXPORT.md) fits or freezes
references offline, joins simulated labels separately, and measures the
cost of evidence capture and export. Stage 3 integration requires separate
work and review.

## Validation checkpoint

Stage 2C started from a clean `6f3da26`. The baseline passed 356 Python
tests including six native SUMO tests and 20 JavaScript tests. After the
changes, 232 application/benchmark Python tests passed, including ten new
Stage 2C tests and six native SUMO tests. The original Methodology 2 and
Methodology 3 suites passed 72 and 62 tests. All 20 JavaScript tests passed.
No regressions were reported by these suites, and no tests were skipped.

`python -m scripts.check_replay` matched all four Stage 2B status and
report SHA-256 digests in legacy and adaptive trust. The opt-in parity
test also compared stage transitions and full status/report output with
evidence enabled. A separate 40-second native SUMO 1.27.1 smoke run with
evidence enabled produced 12 current records and observed 11 handovers,
with NORMAL M2 state and full legacy reputation at the final checkpoint. The dataset CLI uses built-in mobility. Live network
enforcement and cross-platform dataset reproducibility were outside this
validation.
