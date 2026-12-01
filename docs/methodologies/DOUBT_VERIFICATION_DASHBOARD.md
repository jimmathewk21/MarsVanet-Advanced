# Stage 3D Doubt & Verification dashboard

## Use the dashboard

Start MarsNet with `python main.py`. Open **Doubt & Verification** or use
**Inspect doubt** in the Node Inspector. The tab shares vehicle selection
with the map and M2 Traffic Intelligence.

Both the behavioral doubt observer and verification scheduler default to
disabled. Open **Observation settings**, select the components, and choose
**Save for next run**. Reset, a mobility switch that starts a fresh run,
or an application restart applies the saved options. The scheduler requires
the observer. The doubt observer can use M3 alone. M2 scoring requires
collection, preprocessing, and structured evidence to be enabled in the M2
settings. Changing the Stage 3 options leaves those controls and M3 policy
settings under their existing management.

## Read the evidence

| Display | Interpretation |
| --- | --- |
| Behavioral doubt | Greatest eligible M2 or M3 family score. A measured zero is distinct from unavailable evidence. |
| Evidence gap | Fraction of the two expected families without usable evidence. |
| Diagnostic mean | Mean of the usable family scores. |
| Missing-input sensitivity of mean | Range of the mean if each missing family could take any value from zero to one. |
| Family support and reasons | Shows current eligibility, stale evidence, context transition, insufficient references, and other conditions reported by the observer. |

The selected vehicle view uses the approved Stage 3B calculations. A result
can describe behavioral evidence and its availability. Estimating a
maliciousness probability or a statistical confidence interval would require
a different model and supporting data.

Expand **Supporting observations** to see the bounded M2 volume excerpt and
up to four physical observations, retaining the strongest when it is older
than the latest four. The report includes the M2 evidence ID, observation
window, coverage, baseline scope and age, and M3 receipt/report/anchor times
where available. Inactivity clears the selected evidence. A reappearing
vehicle has a new episode. Context and age checks apply on every read.

## Read the queue

The queue count and lanes represent current eligible pending candidates across
the fleet. The table shows the first 12 in dispatch order. The per-vehicle
budget refers to the selected vehicle. All three budgets are usage for the
current simulation-time interval. Admitted, duplicate, expired, capacity
rejected, budget deferred and dispatched totals accumulate within the run.
An expired item can disappear from the pending view before the scheduler's
next reconciliation accounts for it in the cumulative totals.

Each row shows the route, lane, doubt and gap at admission, creation time,
expiry, and reasons. Click a row to inspect its evidence references and
claim scope, when present. Vehicle advisories are identified explicitly.
Claim identities appear when supplied by an authorized in-process adapter.
The details use the existing bounded scheduler history and display at most
eight recent decisions. Dispatch represents a handoff to an investigation
consumer. Selecting a row is a read-only operation.

To reproduce a built-in demonstration, enable the observer and scheduler,
reset, leave M3 enabled, and select **Combined attack** in **Live simulation**.
Return to **Doubt & Verification** and inspect V07. With sufficient distinct
physical evidence the existing scheduler can admit an elevated-doubt advisory.
The tab is also usable in normal traffic with an empty queue. The application
offers the authorized claim adapter and dispatch consumer as Python interfaces.

## API and polling

`GET /api/state?dv_vehicle=V07` adds `doubt_verification` with schema
`marsnet.doubt_verification.dashboard.v1`. Requests without this opt-in
retain their existing state and report contracts.

| Field or request option | Meaning |
| --- | --- |
| Session, generation, vehicle, presence episode, time, running | Identity and clock markers for the selected observation. The browser invalidates previous selections and generations. |
| Settings and prerequisites | Active and next-run flags plus current M2 and M3 availability. |
| Parameters and budget | Actual scheduler parameters from the backend and the current interval's global, selected-vehicle, and audit usage. Disabled configurations report the implemented experimental defaults. |
| `doubt`, `doubt_token`, `dv_doubt` | Bounded selected-vehicle evidence. Supply the previous token to reuse the matching body. A null token clears it. Evaluation time stays in the envelope on a token hit. |
| `queue`, `queue_token`, `dv_queue` | Full occupancy and lane counts, up to 12 pending rows and 8 recent decisions, and the run totals. Supply the previous token to reuse the matching body. Budget usage stays in the envelope on a token hit. |

`POST /api/doubt/settings` accepts both boolean fields `observer` and
`scheduler`. It validates the dependency, persists pending preferences
atomically using the controller profile, and returns `active` and
`next_run`. A failed write rolls back the pending preferences. The read-only
experimental parameter display uses the existing settings classes.

The HTTP handler captures state and immutable Stage 3 records together under
the simulation lock. The scheduler read requests applicable doubt results
only for the selected and pending vehicles. The read uses recorded M2 and M3
observations and existing freshness and eligibility checks. It assembles
the conditionally returned bodies outside the lock. State threshold display
counts in-window handovers without pruning the detector's deque. Simulation
ticks still remove expired handovers when M2 is disabled.

The dashboard shares the existing serial state poll, scheduled 450 ms after
the prior request completes. Other tabs and hidden documents use the
ordinary poll. Dashboard reads use no measurement writers, scheduler
admission, audit draws, budget consumption, dispatch, or reconciliation.
Paused simulation time freezes age and budget periods. A same-provider SUMO
reconnect uses the existing Stage 3 freshness guards. Reset and a new mobility
run advance the generation and invalidate earlier bodies.

## Validation

The approved starting checkpoint was `2811fbb`. The four deterministic
legacy and adaptive status and report hashes match the checkpoint. Paired
poll/no-poll replays used identical explicit consumer operations, comparing
status, reports, packet outcomes, M2 evidence, doubt, scheduler decisions,
pending order, budget usage, and the existing and scheduler RNG states.
The test suites passed 277 application Python tests (including six native
SUMO cases), 134 historical Python tests, and 27 JavaScript tests. There were
zero failures and skips.

With SUMO 1.27.1 and TraCI, 80 dashboard reads over 40 simulated seconds
covered pre-departure state and 11 handovers. A forced disconnect paused
simulation. Reconnecting preserved the presence episode, pending authorized
claim, and budget usage. Reset cleared the candidate and invalidated its
previous tokens.

To reproduce the automated checks from the repository root, run the commands
below. Set `RUN_NATIVE_SUMO=1` in your shell before the first command to
include the native lifecycle suite when SUMO and its Python tools are installed.

```text
python -m unittest discover -s tests -q
python -m unittest discover -s research/baselines/Methodology2/tests -q
python -m unittest discover -s research/baselines/Methodology3 -p 'test*.py' -q
node --test tests/frontend/test_dashboard_ui.js
python -m scripts.check_replay
```

## Backend performance

An in-process seed-14 benchmark used the 12-vehicle adaptive simulator with
M2 evidence, the observer, and the scheduler enabled. Each sampled run
stepped through 60 simulated seconds at 0.1-second resolution, switching
to the built-in combined scenario at 30 seconds. State was serialized every
0.5 simulated seconds with the HTTP handler's compact UTF-8 JSON settings.
The dashboard condition added V07's projection and reused both tokens.

| Measurement | Result |
| --- | --- |
| Additional JSON bytes per enabled projection | Median 3,182, range 1,661–6,458. The base payload median was 231,937 bytes. |
| Additional JSON bytes with both components disabled, explicitly requested | 737 |
| Capture under lock, p50 / p95 | 104.0 / 217.5 µs |
| Assembly outside lock, p50 / p95 | 103.2 / 198.8 µs |
| Total projection, p50 / p95 | 215.7 / 385.8 µs |
| Token hits in a continuously advancing 120-poll sample | 96 queue hits and zero doubt hits as evidence changed. The paused HTTP test covers doubt token reuse. |
| Full 24-candidate fixture | 14,276 additional bytes cold, 909 when both tokens matched, 12 displayed rows, and 445.5 µs capture p95. |
| Four alternating pairs of full-run wall times | Median 1.892 s with ordinary state and 1.842 s with the projection. The run ranges overlapped at 1.794–2.100 s and 1.763–2.299 s, respectively. |

The wall times do not resolve a runtime overhead within the sample's
variation. The projection timings exclude transport and client work. To
repeat the measurement, use `SimEngine.status()` with and without
`capture_dashboard`/`dashboard_view` on the same tick schedule, enabling M2
volume evidence from local, regional, and global baselines. Pass both
returned tokens into the next projection. Time capture and assembly
independently with a monotonic clock. The full-queue fixture uses two
authorized critical claim requests per vehicle to exercise the queue bound.

## Browser performance

The desktop and mobile layout uses existing styles and stable DOM cells.
The candidate table preserves its row nodes when represented candidates
retain their identity. Supporting observations and recent decisions render
when expanded.

Chrome 158 on Windows showed the complete panel without horizontal page
overflow at viewport widths of 320, 390, 1024, and 1440 px. Selecting V07
updated the view in 545 ms. A 30-second observation at 4× speed advanced
118.88 simulated seconds on the built-in 12-vehicle combined scenario.
61 state requests and 61 dashboard render calls were observed at 2.03 Hz.
Dashboard render time totaled 13.0 ms, with a 0.60 ms maximum. The panel
finished with 182 elements, down from 187, and the mutation observer saw
30 child insertions during the run. Chrome DevTools reported approximately
1.51 MiB before and 1.65 MiB after forced garbage collection for the page's
JavaScript heap. This short, page-wide sample has no long-run memory trend.
Browser FPS was unavailable from this run.

To repeat the interaction check, start the built-in demonstration above,
observe the candidate queue and evidence while selecting another vehicle,
then change simulation speed to 4×. In Chrome DevTools, use viewport emulation
for the four widths and Network filtering on `/api/state` to count completed
requests per second. Measure `renderDoubtPanel` calls and the panel's DOM
subtree during the same window. The heap figures use Chrome DevTools Protocol
`HeapProfiler.collectGarbage` followed by `Runtime.getHeapUsage` before and
after the sample.

## Scope

Stage 3 is complete for the approved observer, scheduling and dashboard
scope. M4, production calibration, and independently collected verification
outcomes are separate research milestones.
