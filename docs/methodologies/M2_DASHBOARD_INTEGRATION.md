# Stage 2D M2 Traffic Intelligence

## Open the dashboard

Start MarsNet with `python main.py`. Open **M2 Traffic Intelligence** in the
navigation or use **Inspect M2 traffic** on a vehicle in the Node Inspector.
Both views share the selected vehicle. The traffic view shows its current RSU,
region and existing M2 mitigation stage. The Node Inspector continues to show
adaptive trust, reputation and controller decisions.

Under **Traffic collection settings**, select the components to enable and click
**Save for next run**. Collection, preprocessing and structured evidence are all
off by default. Preprocessing requires collection. Structured evidence requires
preprocessing. The dashboard shows the active options and signals pending
changes. Reset, switching mobility providers to start a fresh run, or restarting
the app applies saved options. The simulator persists these preferences with the
controller profile. Existing profiles without `m2_traffic` use constructor
defaults.

## Read the measurements

| Panel | What it shows |
| --- | --- |
| Raw rolling observations | [Stage 2A](M2_TRAFFIC_FEATURES.md) values for the selected 1 s, 5 s or 30 s rolling window by default. Choose offered outgoing or delivered incoming traffic. Read packet and byte rates, packet size mean/minimum/maximum/variance, interarrival mean/variance, burstiness as a coefficient of variation, and destination or source concentration as a fraction. |
| Medium-window reference and evidence | The [Stage 2B](M2_BASELINE_PREPROCESSING.md) sample interval and context, raw and transformed values, standardized score and signed bounded deviation. Available references include scope, fallback, key, version, sample and vehicle counts, context coverage, update time, age at sampling, and per-feature statistics on the transformed scale. |
| Structured evidence | With the [Stage 2C](M2_STRUCTURED_EVIDENCE.md) option enabled, the medium window also shows the mitigation stage at sampling and separate quality and anomaly codes. |

The raw panel updates at most once per simulation-second bucket for a stable
selection and context. Its timestamp can differ from the medium-window sample.
The medium-window panel lists the sample's actual coverage and age in simulation
seconds. Pausing the simulation also pauses evidence aging.

| Display | Meaning |
| --- | --- |
| `0` with its unit | A measured zero. |
| Missing / invalid | The collector or preprocessing returned a null or flagged the feature. |
| Insufficient observations | A window is still filling, or a statistic requires more packets. Partial-window rates display with their observed duration. |
| Truncated observation | A collector window exceeded retained observation capacity. Fields which depend on the truncated data can be missing. |
| Insufficient baseline / stale reference | The sampled comparison has no sufficient or fresh reference. A per-feature reference can also be insufficient when the overall baseline matched. |
| Unavailable standardized value | A score is unavailable, including when the selected reference has zero variance. A bounded deviation may still be available. |
| Context transition | A completed sample spans a context change, or a newer motion context has superseded the cached comparison. Raw rolling windows can include traffic across an association change. |
| Stale evidence | A cached medium sample is older than one medium window. Its values are withheld. |
| Collection disabled / awaiting observation / vehicle absent | The current run has collection off, the active vehicle is waiting for a sample, or the vehicle is outside the active fleet. |

Read a bounded deviation as a signed descriptive comparison from −1 to +1.
Use quality codes to assess observation and reference conditions. Use anomaly
codes to identify patterns flagged by Stage 2C. The dashboard has no estimated
maliciousness probability.

For example, in a deterministic normal run with seed 14 and 0.1 s steps,
V07's first medium window ended at T+5 s, with RSU-2 and region east, 5.2
packets/s outgoing, `log1p` value 1.8245 and `CONTEXT_TRANSITION`. Both
reference-based values were unavailable. At T+20 s, its outgoing rate was
5.4 packets/s with `log1p` 1.8563, standardized value −0.0350 and bounded
deviation −0.0404. It used a global fallback of seven windows from four
vehicles, last updated at T+15 s.

## HTTP contract

`GET /api/state?m2_vehicle=V07` adds a single `m2_traffic` property to the
ordinary state response. Each response includes the requested vehicle, schema
`marsnet.m2.dashboard.v1`, simulation time, server session and run generation,
active and next-run settings, current context, current M2 state, and
`sample_status`. If the vehicle is unknown or inactive, the projection uses
`vehicle_unavailable`.

| Field or query parameter | Contract |
| --- | --- |
| `raw` / `raw_token` | One timestamped snapshot containing the three rolling windows for the selected vehicle. Each window contains the requested and observed durations, quality, and fixed incoming/outgoing measurement fields. |
| `sample` / `sample_token` | At most one current medium-window sample. With evidence enabled, this is a serialized Stage 2C record plus `reference_statistics` for the exact Stage 2B reference used. With preprocessing alone, the response carries the Stage 2B fields and feature schema. |
| `m2_raw`, `m2_sample` | Send the last matching opaque tokens for this vehicle to omit unchanged bodies. A non-null token with an omitted body means reuse that body only if its token matches the cache. A null token clears it. |
| `sample_age_seconds` | Simulation-time age of an available sample. Reference age inside `sample.baseline` is captured at sampling. |

The read captures the state, rolling statistics and immutable evidence under
the engine lock. Projection performs no model fitting or dataset generation. It
returns no per-packet history or research labels. Existing state clients omit
`m2_vehicle`, and `GET /api/report` retains its original contract.

`POST /api/m2/settings` accepts a full JSON object with boolean
`collection`, `preprocessing` and `evidence` fields. It validates dependencies,
persists atomically and returns `active` and `next_run`. A save failure rolls
back the pending preferences.

## Performance and validation

The M2 tab uses the existing serial state poll, 450 ms after each prior request
completes. Hidden documents and other tabs request ordinary state. The browser
retains one vehicle's raw snapshot and one medium sample, and patches existing
DOM cells when their values change. Selecting another vehicle, leaving the tab
or resetting discards that cache. Server tokens and the client's selection
revision guard against earlier snapshots.

The Windows backend benchmark ran four trials per configuration with the same
seed-14, 120 s combined scenario, adaptive trust, all three observation
components enabled, 0.1 s simulation steps and JSON state serialization every
0.5 simulated seconds. The projection requested V07 and echoed tokens.

| Measurement | Result |
| --- | --- |
| Wall time, median | 3.787 s ordinary / 3.890 s with projection, +0.103 s (2.7%). |
| Projection cost per poll | 0.161 ms median, 0.235 ms p95 inside the lock, excluding serialization. |
| Additional JSON bytes | 3,059 median, 2,206 mean, 7,138 maximum. Median ordinary state was 283,991 bytes. |
| Representative extra bytes | 441 with collection disabled, 605 for a token hit, 7,083 for a full raw snapshot and matched sample. |

The wall-time distributions overlap. The run measures the optional dashboard
projection on top of the already enabled observation pipeline in the 12-vehicle,
in-process simulator.

Headless Chrome 158 on Windows exercised opt-in controls, reset, vehicle
selection, raw-window and direction changes, and inspection against a global
fallback. At 320, 390, 1024 and 1440 px, both the page and M2 panel fit the
viewport without horizontal overflow. Over 30.0 wall seconds at 4× speed the
simulation advanced 119.4 seconds. Chrome issued 62 state requests (2.07/s) and
observed 62 M2 render calls after the initial build. Those calls took 6.5 ms
total, with a 0.2 ms maximum, and added zero DOM elements. These measurements
cover the render function and state requests. FPS, heap and interaction latency
remain unmeasured.

The regression run passed 239 application Python tests, including six native
SUMO 1.27.1 tests, 134 historical Methodology 2 and 3 tests, and 23 Node tests.
In a separate 40 s native run, 39 polls returned available evidence for V07.
The projection withheld samples during context transitions and
reported V07 absent before departure. The fleet recorded 11 handovers.
The four deterministic status/report hashes matched Stage 2C checkpoint
`a794af1`. A separate opt-in replay compared polled and unpolled evidence,
status and reports in legacy and adaptive modes.

## Scope

The view exposes the current vehicle and latest sample only. References
can be unavailable early in a run or during frequent context changes.
Collection and preprocessing keep their Stage 2A and 2B settings and costs.
The UI switches components on or off for the next run. Custom window lengths,
baseline settings and evidence thresholds remain programmatic configuration.

The [Stage 3B observer](BEHAVIORAL_DOUBT.md) reads the versioned Stage 2C
evidence contract in process and uses the same context and sample-age guards.
Stage 2D reads the observational pipeline and leaves detection, enforcement,
trust and research label semantics with their existing implementations.
