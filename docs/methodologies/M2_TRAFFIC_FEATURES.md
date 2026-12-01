# Stage 2A — Traffic observations and rolling statistics

Stage 2A adds an opt-in simulator collector. It produces per-vehicle raw
observations and descriptive statistics in simulation time. Use it from a
Python session at the repository root:

```python
from backend.core.engine import SimEngine
from backend.security.m2_traffic.windows import WindowLengths

sim = SimEngine(seed=14, traffic_windows=WindowLengths(short=1, medium=5, long=30))
for _ in range(300):
    sim.step(.1)
print(sim.traffic_snapshot("V07"))
```

The 1, 5 and 30 second windows are experimental defaults. Choose increasing
lengths between 0.1 and 120 seconds. Without `traffic_windows`, collection is
disabled and `traffic_snapshot` returns `None`. The [Stage 2D dashboard](M2_DASHBOARD_INTEGRATION.md)
can request a bounded projection of these windows for one vehicle. Default
status and report payloads exclude collector state. [Stage 2C structured evidence](M2_STRUCTURED_EVIDENCE.md)
and [offline exports](../research/M2_DATASET_EXPORT.md) build on those observations.

The [Stage 2B reference and preprocessing layer](M2_BASELINE_PREPROCESSING.md)
consumes these observations as a separate opt-in component.

## Current detector audit

- `backend/security/m2_traffic/detector.py` adapts the original
  `research/baselines/Methodology2/scripts/mobility_detector.py` and
  `med2_config.py`. The existing detector watches victim-bound telemetry and
  flood UDP from sources at the allowed RSU. Safety messages are out of scope.
- In NORMAL the detector counts arrivals in its existing 5 s window. It divides
  by the observed span and uses a divisor of `min(1 s, window)` when the span is
  below 1 s. Its default threshold is 120 pps. At least five associated vehicles
  or average speed below 5 m/s selects 90 pps. At most two vehicles and average
  speed at least 10 m/s selects 150 pps. Two or more modeled handovers/min over
  60 s raise the threshold floor to 150 pps.
- At or above the threshold, METER installs a 500 kbps budget. Stage 1 uses
  the change in offered ingress counters divided by the time between roughly
  1 s samples. A sustained elevated rate after the default 10 s dwell can
  trigger a 30 s BLOCK. The default meter lifetime is 15 s. With no further
  observed traffic in BLOCK, expiry restores NORMAL and clears observation
  state. The baseline reset gap is 30 s.
- In `backend/core/engine.py`, the selected static M1 DROP prevents M2
  observation. Otherwise eligible packets reach M2 before meters and modeled
  link outcomes. Static DROP and M2 BLOCK take precedence. Applicable
  independent budgets must all admit the packet. Then modeled radio loss and
  backhaul congestion can affect delivery. The collector reads data after
  this accounting and never feeds a rate, threshold or decision back into it.
- The M3 adapter already parses, binds and validates safety reports received
  at the controller. The collector uses those actual results. It adds no
  physical-consistency checks. Region comes from the modeled vehicle position
  and the existing trust catalog, with no change to its storage or scoring.

## Observations and derived statistics

| Area | Direct observations | Derived fields |
| --- | --- | --- |
| Volume | Outgoing attempts and their payload sizes, including dropped attempts. Incoming deliveries only. | Packets/s, bytes/s, bits/s, payload-size min/max/mean and population variance. |
| Timing | Simulation timestamps, including multiple packets in one tick. | Mean interarrival, population variance and coefficient of variation. Short rate compared with medium and long as `(short - reference) / reference` only for complete windows and positive references. |
| Communication | Simulated path category, peer, protocol and destination port. | Category, protocol and port counts, distinct peers and maximum peer share. Outgoing peers are destinations. Incoming peers are senders. V2I includes simulator paths relayed through infrastructure. |
| Safety | UDP/5005 packets. Controller results such as malformed, identity rejected, scored, unchecked, same-timestamp duplicate or older timestamp. | Safety frequency, malformed ratio over controller observations, consistent ratio over scored reports, and mean checker severity. The adaptive duplicate ratio counts repeats of the latest timestamp among timestamp-evaluable adaptive observations. Older timestamps are counted separately because their novelty is unknown. Legacy duplicate ratio is unavailable. |
| Mobility | Speed, association, modeled region, and completed handovers. | Acceleration from consecutive active speed samples. Associated vehicle count measures the current RSU group, including the subject. Handover frequency uses observed time. |
| Sustained elevation | Existing M2 threshold comparison sampled at committed ticks. | Time the over-threshold result has been held continuously. Unavailable outside eligible association, while blocked or when the detector supplies no comparison. A known below-threshold reading gives zero. |

A rolling interval includes `(now - width, now]`. Cold rates use observed
seconds since first appearance and carry a `warming_up` flag. Zero interval
duration gives no rate. An active, observed window with no traffic can report
zero. Unobserved motion, undefined ratios, missing gaps and inactive traffic
statistics are `None`. Bursts at the same simulation timestamp have zero
interarrival gaps. The coefficient of variation is unavailable when the mean
gap is zero. This cannot reveal arrivals within a simulator tick.

The collector groups packets by simulation timestamp, updates per-window
counters incrementally and evicts expired buckets from deques. Snapshot work
scans small metric distributions instead of packet history. Each vehicle,
stream and window retains at most 4,096 completed buckets and a stream can
also hold one pending bucket. Metric key cardinality is bounded by the
simulator's vehicle roster, packet size classes, and protocol and port set.
`truncated` marks capacity loss, and affected stream statistics are null
until the missing interval expires. Sequence and time checks reject replayed
or reordered packet observations. Handover preserves the current vehicle
window. Departure clears the appearance's collector state and reentry starts
cold, so gaps and acceleration never bridge an absence. A simulator reset or a
mobility provider switch resets collection along with the existing run state.

These are simulator observations and descriptive statistics. They do not
identify legitimate behavior or estimate anomaly probabilities. No baseline
is fitted and no scenario label, attacker flag or outcome label is stored as a
predictor. Delivered traffic can still reflect policy decisions, and modeled
ports and topology can correlate with scenarios. Future feature export must
keep those limitations visible and select inputs without leakage.

## Reproducible collection cost

Measured on the local Windows checkout with Python 3.12.7. Use seed 14,
`lane_v2`, adaptive trust, the combined workload, 1,200 steps of 0.1 s, and
the default windows. Warm up each setting once, then alternate the order of
five off/on pairs. Time only the `step` loop with `time.perf_counter`. After
each run, compare the existing status to the disabled run. Time one separate
pass calling `traffic_snapshot` for each of the 12 vehicles.

Each run accounted for 45,865 attempted packets. The median of five timed
runs was 2.874 s disabled and 3.502 s enabled, an increase of 21.8% or
about 0.52 ms per step. Snapshot passes ranged from 1.97 to 3.23 ms, including
the warm-up pass. These measurements describe one local workload, not a
scalability or live Linux result.

## Checkpoint

The implementation and focused tests are in `backend/core/engine.py`,
`backend/security/m2_traffic/features.py`, `backend/security/m2_traffic/windows.py`
and `tests/unit/test_traffic_features.py`. The root README links this checkpoint.
`python -m scripts.check_replay` reproduces the legacy and adaptive samples
captured at `39e0e47`. Status and report hashes matched in both modes.
Tests also compared existing payloads with the collector enabled.

Baseline tests at 39e0e47 passed (82 targeted Python and 20 JavaScript).
The final run passed 211 application/benchmark Python tests, including
8 new focused tests and 6 native SUMO 1.27.1 tests. The separate original
Methodology2 and Methodology3 suites passed 72 and 62 tests respectively,
and JavaScript passed 20. No final suite tests failed or were skipped.
A separate 40 simulated second opt-in native smoke observed all 12
vehicles and 11 handovers. Browser, scalability and live Linux validation
were not performed.

Stage 2A has no pending implementation. Stages 2B–2D are pending approval and
estimated at 12–20 engineering hours. Suggested commit message:
`feat(m2): collect rolling traffic features without changing mitigation`.
