# Stage 3B behavioral doubt

## Meaning and calculation

Behavioral doubt reports the strength of the strongest usable observation
family. `D` ranges from zero to one and is null when both families are
unavailable. These are experimental calculations. The
[Stage 3C scheduler](VERIFICATION_SCHEDULING.md) handles experimental
verification eligibility and priority using this evidence.

- **M2 traffic `A`.** Take `max(0, d_pps, d_Bps)` from the existing robust
  deviations for offered outgoing packet and byte rates. They share one family.
  The result carries the original immutable Stage 2C evidence for explanation.
  Raw values, transforms, standardized values, burstiness, peer concentration,
  reason codes, and mitigation appear in that evidence as context.
- **M3 physical checks `P`.** Take the maximum eligible severity of fresh,
  distinct checks in the current episode. A qualified speed violation supplies
  severity even when it is the first report. A displacement or acceleration
  violation requires a comparable anchor in the same episode. A measured zero
  requires the configured number of fresh comparable passes and no eligible
  violation in the retained window.

The supported-family diagnostic mean divides the sum of usable scores by their
count. With `S` the sum of usable scores and `m` the number of missing families,
the sensitivity interval is `[S/2, (S+m)/2]`. This shows how the two-family
arithmetic mean could change if unknown values range from zero to one.
`evidence_gap = m/2` reports the fraction of unavailable expected families.
Both families are expected in this version, including when M2 collection is
disabled. A measured zero counts as usable. Family reasons and provenance carry
quality and freshness separately. Statistical confidence and maliciousness
probabilities require separate calibration and evidence.

## Settings and eligibility

Construct an engine with `doubt_settings=DoubtSettings()` to opt in. The normal
engine, HTTP service, and dashboard use the disabled default. To supply M2
inputs, also enable the Stage 2 collector, preprocessing, and structured
evidence through their existing constructor settings. A physical-only trial
can keep Stage 2 disabled. The result then records the traffic evidence gap.
The [Stage 3D dashboard](DOUBT_VERIFICATION_DASHBOARD.md) uses the same
observer with next-run controls and a bounded evidence inspector.

| Experimental setting | Default and rationale |
| --- | --- |
| `m2_min_coverage` | `1.0` selects the full observation interval. The upstream completeness, truncation, eligibility, and stable-context guards still apply with a lower configured value. |
| `m2_reference_scopes` | `("local", "regional")` accepts the existing category-aware reference paths. Explicitly include `"global"` to study the broader fallback across categories and locations. The observer uses the reference Stage 2 selected. |
| M2 reference and sample age | Reuse the live or frozen Stage 2 reference age setting and the existing medium-window sample lifetime. The observer checks reference age again at evaluation time from its published update time. |
| `physical_max_age` | `5.0` simulated seconds is a short history comparable in duration to the default medium traffic window. It bounds report age, retention eligibility, and anchor interval. |
| `physical_capacity` | `16` accepted observations per active vehicle leaves headroom over about ten reports in five seconds at the simulator's nominal offer rate. |
| `min_comparable_checks` | `2` comparable passes are required for a measured zero. The first passing report establishes an anchor for future comparison. |
| `evaluation_interval` | `1.0` simulated second lets physical evidence refresh between default medium traffic publications. A new Stage 2C sample also triggers an evaluation. |

M2 requires both volume features to have usable signed deviations and
sufficient per-feature reference support. Scope exclusions, insufficient
references, missing fields, context transitions, and stale evidence keep the
family unavailable. The existing M2 volume observations describe offered
traffic, including attempts stopped by policy. Stage 2 remains responsible
for reference fitting.

M3 capture records the original checker result in legacy and adaptive modes.
The observer checks the report clock, repeated or older timestamps, and active
episode before retaining it. The existing adaptive report-time tolerance also
applies to observer eligibility in legacy mode. Rejected identity, malformed
input, invalid time, missing anchors, duplicates, and undelivered safety
reports carry explicit reasons. A policy-censored report supplies no physical
check. Prior eligible checks remain usable until they age out. One latest
diagnostic is retained separately so repeated rejected reports leave the
bounded deque of eligible results intact.

## Integration and lifecycle

`models.py` defines the immutable schema `marsnet.behavioral_doubt.v1`.
`score.py` computes eligibility and the two approved aggregations.
`observer.py` tracks the current presence episode, capped physical checks,
diagnostic, and latest evaluation. The engine captures M3 outcomes at safety
ingress and evaluates after packet handling and Stage 2 evidence publication.
The Stage 2 dashboard and the observer share the same medium-window context
and age checks. `SimEngine.latest_doubt(vehicle_id)` reads an immutable result
under the engine lock, using the scheduled result from the same tick or
evaluating the selected vehicle against the current simulation time.

The result carries run and vehicle identity, episode and evaluation timestamps,
RSU and region, family support and reasons, M2 reference age and sample
interval, and physical report, receipt, and anchor times. A run ID is local to
the engine instance. Handover can make the traffic reference unavailable while
physical evidence for the same episode stays eligible. Departure removes the
episode. A returning ID starts a fresh one, even when the controller retains
its existing trust state. Reset and mobility-provider switches start new runs.
Paused simulation time preserves age. Same-provider SUMO reconnect reconciles
the observed active fleet at the paused time. The traffic family waits for
the next successful substep to recheck the Stage 2 motion context. Changing
M3 mode, enablement or checker bounds clears the observer's physical evidence.

The observer reads measurements and policy context through existing engine
hooks. Forwarding, mitigation, reputation, and confidence continue to consume
their original inputs. Stage 3C handles claim priority and scheduling through a
separate consumer. The scoring inputs are runtime observations, with
offline experiment labels kept in the research export workflows.

## Reproduce the example

Run from the repository root with Python 3.10 or later. This seed-14 built-in
mobility run uses the default legacy M3 mode and explicitly admits the global
reference fallback for comparison. It starts a combined scenario at T+35 s.

```python
from backend.core.engine import SimEngine
from backend.security.doubt.models import DoubtSettings
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.windows import WindowLengths

sim = SimEngine(seed=14, traffic_windows=WindowLengths(),
                baseline_settings=BaselineSettings(), evidence_settings=EvidenceSettings(),
                doubt_settings=DoubtSettings(m2_reference_scopes=("local", "regional", "global")))
for tick in range(401):
    if tick == 350:
        sim.set_scenario("combined")
    if tick in (5, 15, 50, 200, 400):
        result = sim.latest_doubt("V07")
        print(round(sim.t, 1), result.m2, result.m3, result.behavioral_doubt,
              result.diagnostic_mean, result.sensitivity_interval, result.evidence_gap)
    if tick < 400:
        sim.step(.1)
```

| Simulated time | M2 | M3 | Doubt | Mean | Sensitivity | Gap |
| --- | --- | --- | --- | --- | --- | --- |
| 0.5 s | Awaiting observations | First observation | null | null | [0, 1] | 1 |
| 1.5 s | Awaiting observations | 0 | 0 | 0 | [0, 0.5] | 0.5 |
| 5 s | Context transition | 0 | 0 | 0 | [0, 0.5] | 0.5 |
| 20 s | 0, global fallback | 0 | 0 | 0 | [0, 0] | 0 |
| 40 s | 1, global fallback | 0.8 | 1 | 0.9 | [0.9, 0.9] | 0 |

These are deterministic simulation observations. They illustrate the behavior
of the formula under the specified configuration.

## Performance measurement

The Windows in-process benchmark used 12 vehicles, seed 14, adaptive M3,
the full Stage 2 observation pipeline, and 0.1-second steps. Both settings
received a 30-second normal warm-up. Four alternating runs per observer
setting then measured 60 simulated seconds in each workload. Idle suppressed
vehicle transmissions while permitting movement and RSU beacons. Steady used
normal traffic. Burst switched to the built-in combined scenario for the
measurement interval. The observer benchmark included the global reference
scope to exercise the comparison path.

One separate instrumented run per setting and workload measured the
outermost step lock and observer methods with a monotonic high-resolution
clock. Retained bytes sum the reachable per-vehicle Python object graph once
per object, including immutable Stage 2 evidence shared with the observer.

| 60 s workload | Offered packets | Median wall time off / on (s) | Outermost step lock p95 off / on (ms) | Peak retained bytes |
| --- | ---: | --- | --- | ---: |
| Idle | 177 | 0.9817 / 1.0851 | 1.992 / 2.440 | 65,452 |
| Steady | 3,759 | 1.5503 / 1.5747 | 5.775 / 6.099 | 73,604 |
| Burst | 22,959 | 2.7787 / 2.7323 | 8.491 / 7.368 | 73,882 |

| Workload | Median physical capture (µs) | Median calculation (µs) | Median evaluation including engine lookup (µs) |
| --- | ---: | ---: | ---: |
| Idle | — | 25.9 | 38.8 |
| Steady | 8.0 | 30.6 | 45.5 |
| Burst | 7.5 | 27.5 | 39.9 |

Idle produced no physical capture calls. Peak retention was 16 physical
checks per vehicle, 192 total, with at most 12 diagnostics and 12 results.
Wall-time ranges overlapped in all three workloads, limiting conclusions
about overhead from the trial medians. Process memory, multithreaded
contention, and larger fleets remain unmeasured.

## Validation and research limits

The legacy and adaptive status and report hashes match the Stage 2D
`2a47685` checkpoint:

```text
legacy status   cfaf6538a82af365dd4bfc736a4897e9dedf8aad6a0e6040280896a16f341a2e
legacy report   72035284d38c3ab9aec2d630cf88b6b36652867b841ea92078cbd33d06585de9
adaptive status 0c57132ad02fda4c89bd8cb486e3d92af801848490831e86fb7e79c84c8c6ff6
adaptive report e2365e2068c6e450479125bafca954a01820e73a45ca5221784374f6c04e6ca9
```

Paired 60-second replays with the Stage 2 pipeline
enabled compare status, reports, packet outcomes, M2 evidence, and traffic and
visual RNG states across observer settings. A separate 40-second native SUMO
1.27.1 run recorded 11 handovers and confirmed episode continuity through a
paused disconnect, reconnect and traffic-context recheck on resume. It also
checked reset and pre-departure absence. The application passed 250 Python
tests, including six native SUMO tests. The historical methodology suites
passed 134 tests and the JavaScript suite passed 23. These suites finished
with zero failures or skips.

The maximum is intentionally sensitive to a single eligible violation.
The capped state can omit older checks at higher than nominal report rates.
The legacy and adaptive observer paths share a clock/episode guard, while
their underlying checker and security histories retain their existing
behavior. Context-dependent reference scarcity, reference-population bias,
and correlated or noisy checks warrant later sensitivity analysis. The
numerical examples establish deterministic behavior for this simulator and
configuration. Calibration requires labeled evaluation across representative
workloads and independently collected evidence.
