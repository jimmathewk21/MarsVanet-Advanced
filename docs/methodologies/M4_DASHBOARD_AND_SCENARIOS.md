# M4 dashboard and synthetic scenarios

## Running M4

Start the localhost dashboard with `python main.py`. In **Doubt & Verification**,
enable both the observer and scheduler and save for the next run. In
**M4 — Hybrid Verification**, open **Next-run settings**. Enable structured
messages (Stage 4B), evidence collection (Stage 4C), and live verification
(Stage 4E), then choose a method and save. Evidence collection requires
structured messages. Live verification also requires the Stage 3 observer
and scheduler. The next reset, mobility-provider change to a fresh run,
scenario start, or app restart applies the saved options. A running
session keeps its configured method. All three M4 capabilities default to off.

The default method is **Grouped quality-weighted** (C). **Unweighted** (A)
and **Reputation-weighted** (B) are the existing comparison methods. Select
C for the demonstrations below. Thresholds and budgets come from the
backend. See the [corroboration methodology](M4_MATHEMATICAL_CORROBORATION.md)
and the [live pipeline](M4_LIVE_HYBRID_VERIFICATION.md).

## Reading the panel

- The overview separates current session occupancy, awaiting replies and
  rolling query and byte budgets from cumulative offers, deliveries,
  deferrals, timeouts, dispositions and outcomes. A delivered reply can
  carry an unknown status or yield no usable observation.
- Sessions show claimant, claim and presence episode, scheduler route,
  priority, phase, timestamps, query count and disposition. Remaining time
  follows simulated time and stops when paused. The recent outcome list
  separates completed, expired or cancelled sessions from handoffs that
  produced no session. Outcomes retain their run identity and evidence
  assessment time and distinguish active from passive-only completion.
- Select a vehicle via the shared selector, then choose a claim, session
  or outcome. The claim inspector shows scope, validity, requested urgency,
  actual authorization, delivery origin, validated relay receipts and
  lifecycle. An unexamined claim has no factual outcome. A contradiction
  describes opposing evidence and gives no finding of malicious intent.
- The assessment shows direction, evidence strength, both evidence masses,
  conflict, effective group count, maximum group share, full-coverage
  groups, leave-one-group-out range, evidence counts, disagreement and
  decision gates. Direction is a bounded evidence balance. Effective groups
  summarize modeled dependence and weights. The leave-one-group-out range
  measures sensitivity to removing one observed group. Unavailable values
  are distinct from zero. Confidence-dependent methods can lack usable
  confidence. Weak, conflicting and unstable evidence have distinct reasons.
- Witness rows show capture roots, provenance, receipt and expiry, scope
  and covered interval, quality, freshness, direction, weight, group and
  eligibility. Checked-clear reports supply opposing evidence when
  applicable. Unknown and ambiguous reports have distinct labels. A relayed
  observation retains its original capture root. Radio reachability indicates
  transport opportunity. Coverage comes from observation metadata. A stored
  assessment remains a historical read after its observations expire.

## API, bounds and lifecycle

| Request | Behavior |
| --- | --- |
| `GET /api/state?m4_vehicle=V01` | Adds `m4_verification` with schema `marsnet.m4.dashboard.v1`, run/session stamp, selected vehicle and episode, simulation clock, settings, limits, usage, counters, content token and optional body. |
| `m4_claim=<episode>:<claim-id>` | Selects a retained claim or its associated assessment for the chosen vehicle. With no selection, the view chooses the newest current claim first. |
| `m4_token=<token>` | Omits the unchanged body and still returns the live clock, usage, counters, settings and token. A different target or run has its own token. |
| `GET /api/m4/scenarios` | Returns the static list of fixture IDs and labels. |
| `POST /api/m4/settings` | Saves booleans `application`, `collection`, `live` and `method` for the next run after dependency validation. Method values are `unweighted`, `reputation_weighted`, and `grouped_quality_weighted`. |
| `POST /api/m4/scenario` | Accepts `{"scenario":"active"}` or another catalogue ID, validates prerequisites and starts a fresh explicit simulation run. |

The body contains up to eight claims, twelve outcomes and twelve non-start
handoffs, and the existing configured concurrent session limit (six by
default). One selected assessment carries at most twelve evidence rows and
eight groups. Counts and gates come from the complete retained assessment.
The bounded claim archive retains up to 32 lifecycle entries per run and
four validated relay receipts per claim. Typed fields and existing
identifier bounds limit payloads. The browser renders message fields as
text. Ordinary state and report responses retain their established schemas.

The existing serial state poll requests M4 data only while the tab is
visible. The server captures immutable views under the engine lock and
builds the response after release. Reads never perform assessments or
consume a handoff, query budget or random draw. The view discards stale
responses after selection or run changes and filters sessions whose deadline
has passed or whose claim is unavailable. Episode IDs distinguish a
returning vehicle from a prior presence. Handover uses current scope for
pending authorization. Pausing preserves the current clock. Reset or a
fresh mobility generation clears prior projections. A native disconnect
pauses progression. A same-provider reconnect preserves the current run.

## Deterministic demonstrations

In **Synthetic scenarios**, choose a fixture and select **Start new run**.
Use built-in mobility, Method C, legacy trust and zero modeled loss for the
reference run. The offline harness uses engine seed 14 and 0.1 s steps.
The server uses the configured simulation seed and its ordinary clock, so
mobility or channel settings can affect which vehicles and packets are
available. Run each early case for 3 simulated seconds, **Low-doubt
randomized audit** for 35.5 seconds, and **Constrained capacity and session
saturation** for 13 seconds. Select the claimant and the fixture claim in
the M4 tab. Select recent outcomes to inspect the delivered roots, assessment
and queries. For the audit enable the three Stage 2 options before launch.
For capacity set RSU backhaul to 0.25 Mbps in Controller configuration.

The fixtures use delivered lane-obstruction claims represented by the
existing blocked-lane predicate. The critical cases use the ordinary
authority adapter with a fixture-scoped issuer. The audit uses ordinary
factual claims, a five-second audit bucket, seed 31, probability 1 and a
local/regional/global baseline fallback for its isolated run. It submits at
19.5 s for a warm-up. V02 had legacy reputation 1.0 and behavioral doubt 0
at claim time, with unavailable M2 doubt and measured M3 doubt 0. The
capacity fixture uses one concurrent session, one query offer per rolling
window and a one-byte accepted-reply cap to exercise actual deferrals. These
experimental overrides expire when a normal run starts.

`P` and `A` count passive and active roots delivered to the session.
`Q` counts query offers. `S` is corroboration direction, `T` is usable
strength and `X` is conflict. Critical rows use the reserved critical-claim
route. Every row with Q = 0 incurred zero active query or reply bytes.

| Fixture ID | Claim and route | Delivered evidence and resources | Diagnostics and outcome |
| --- | --- | --- | --- |
| `passive` | V01 `fixture-1`, critical | P2 supporting, A0, Q0 | S +1, T 1.983, X 0, corroborated. |
| `active` | V01 `fixture-1`, critical | P1 supporting, A1 supporting, Q1. One 379-byte query and one 894-byte reply delivered. | S +1, T 1.967, X 0, corroborated after reassessment. |
| `checked_clear` | V01 `fixture-1`, critical | P2 checked-clear, A0, Q0 | S −1, T 1.983, X 0, contradicted. |
| `low_doubt` | Eight factual claims from V01–V08. V02 `fixture-2` and V04 `fixture-4` entered via the audit route. | P2 checked-clear for each session, A0, Q0. Other claims remained unexamined. | V02 S −1, T 1.917, contradicted. V04 S −1, T 1.083, insufficient on the later audit. |
| `shared_lineage` | V01 `fixture-1`, critical | P2 false support reports with a known shared capture chain, A0, Q0 | S +1, T 0.992, one group, insufficient. |
| `independent_false` | V01 `fixture-1`, critical | P2 false support reports without an observed dependency, A0, Q0 | S +1, T 1.983, two groups. False corroboration. |
| `visibility` | V01 `fixture-1`, critical | P2 unknown due to occlusion, A0, Q0 | S unavailable, T 0, insufficient. |
| `conflict` | V01 `fixture-1`, critical | P1 supporting and P1 checked-clear, A0, Q0 | S 0, T 1.983, X 1, leave-one-group-out [−1, 1], conflict. |
| `clearance` | V01 `fixture-1`, critical after 0.8 s | Initial captures expire at 0.35 s. Later checked-clear reports arrive outside the claim window. P0, A0, Q0. | S unavailable, T 0, insufficient for the original report. |
| `capacity` | Four admitted claims, V01–V04 `fixture-1` through `fixture-4`, critical | P0, A0. Q2 delivered, both timed out, 789 query bytes, zero accepted reply bytes. Peak one session, 77 slot and 75 budget deferrals. | S unavailable. Three insufficient outcomes by 13 s. |

The reproducible assertions are in `tests/unit/test_m4_dashboard.py`.
From the repository root run
`python -m unittest tests.unit.test_m4_dashboard -v`. The `fixture` and
`advance` test helpers reproduce the table with the cutoffs above. To
inspect programmatically call `projection(sim, vehicle)` or read
`sim.live_verification_snapshot()` for outcome records and cumulative
resource usage. Offline environment labels remain in the research harness.
Only delivered captures, claims, provenance and outcome records reach the
runtime inspector. A test varies the hidden event label with identical
delivered evidence and checks assessment and API parity. The test also checks
that the wire projection excludes attacker and ground-truth label fields.

## Network and feedback

The Stage 4F probe repeats the Stage 4E adaptive-trust burst at seed 14.
After 30.4 s warm-up, it offers six background observations per tick
before or after ordinary forwarding for 14 ticks of 0.1 s. Every tick
includes an opt-in M4 capture and projection. The enabled cell completes
one contradicted session with a delivered 408-byte query and 823-byte
reply, zero inconclusive or expired outcomes. The two offers add 1,231
bytes to the 52,812-byte baseline application load.

| RSU capacity and background offer order | Safety disabled → enabled | Telemetry disabled → enabled | APP_DATA disabled → enabled |
| --- | --- | --- | --- |
| 2 Mbps, either order | 63/63 → 63/63 | 24/24 → 24/24 | 83/83 → 85/85 |
| 0.25 Mbps, before safety | 53/63 → 52/63 | 14/24 → 13/24 | 72/83 → 72/85 |
| 0.25 Mbps, after safety | 63/63 → 63/63 | 24/24 → 24/24 | 61/83 → 61/85 |

The constrained before-safety cell delivered 45,814 application bytes with
live M4 disabled and 45,770 with it enabled. The early Stage 2 paired
snapshot for V02 measured five packets and 1,300 bytes versus six packets
and 2,123 bytes. M2 doubt was unavailable, M3 and overall doubt remained 0,
and mitigation remained M2 `NORMAL` and M3 `OBSERVED`. In the separate
Stage 4E usable-baseline probe at T+20.2, the short window increased from
six packets and 1,720 bytes to seven and 2,557 bytes. Usable M2 and overall
doubt stayed 0 through T+21.4. M4 traffic therefore enters the Stage 2
features that can drive new advisory demand. These samples showed no
increase in witness doubt or mitigation. Reproduce the paired probes
using the [Stage 4E burst procedure](M4_LIVE_HYBRID_VERIFICATION.md#network-and-feedback)
and call `capture_dashboard` and `dashboard_view` after each step. The
simulator does not model queued end-to-end safety delay.

## Performance and regression

The selected projection is measured independently of socket latency on
Windows. The ordinary state JSON was 33,218 bytes near the reference run
start. The saturated shape uses 32 retained outcomes and 128 evidence
records before projection caps. Timings include projection assembly and
JSON encoding. The token avoids repeat transmission of the body.

| Projection | Added full / token-hit bytes | Full p50 / p95 | Token-hit p50 / p95 |
| --- | --- | --- | --- |
| Disabled | 908 / 827 | 18.8 / 19.2 µs | 18.0 / 18.3 µs |
| Active collection | 4,741 / 1,043 | 169.8 / 340.1 µs | 132.9 / 264.5 µs |
| Completed | 5,627 / 1,253 | 207.9 / 340.5 µs | 159.3 / 267.1 µs |
| Saturated shape | 19,264 / 1,253 | 727.1 / 1,399.0 µs | 518.9 / 1,017.3 µs |

Under-lock p50/p95 was 460.3/889.6 µs for ordinary state,
40.0/91.9 µs for the additional capture, and 498.4/1,004.5 µs combined.
Chrome 158 on Windows showed no horizontal overflow at 320, 390, 1024 or
1440 CSS px. Shared selection responded in 530 ms in the final run. In
30.003 wall seconds at 4×, simulated time advanced from 2.813 to 122.986 s.
Chrome recorded 62 state requests (2.066 Hz), with 62 panel renders totaling
3.2 ms and a 0.20 ms maximum. The panel stayed at 289 DOM elements.
Post-GC JavaScript heap moved from 1,549,040 to 1,642,348 bytes during this
short sample. Long-duration heap behavior and FPS were outside the measurement.

All four disabled-M4 status and report replays match the Stage 4E
checkpoint `c60e8b4`. Run `python -m scripts.check_replay` to reproduce.

| Replay | SHA-256 |
| --- | --- |
| Legacy status | `cfaf6538a82af365dd4bfc736a4897e9dedf8aad6a0e6040280896a16f341a2e` |
| Legacy report | `72035284d38c3ab9aec2d630cf88b6b36652867b841ea92078cbd33d06585de9` |
| Adaptive status | `0c57132ad02fda4c89bd8cb486e3d92af801848490831e86fb7e79c84c8c6ff6` |
| Adaptive report | `e2365e2068c6e450479125bafca954a01820e73a45ca5221784374f6c04e6ca9` |

Enabled legacy and adaptive runs with matched actions
compare full status and report, forwarding, packet outcomes, mitigation,
reputation, confidence, M2 evidence, behavioral doubt, Stage 3 scheduling
and sequencing, Stage 4B claims, Stage 4C observations and queries,
Stage 4D assessments, Stage 4E outcomes and budgets, and existing and M4
randomness with and without state polling. Native SUMO validation also
exercises a fixture and clears selected state across provider generations.
Validation passed 489 Python tests (including 10 native SUMO and 134
historical methodology tests) and 30 JavaScript tests, with no failures or
skips.

## Stage 4 completion and research limits

Stage 4A specifies the architecture and ground-truth separation. Stage 4B
delivers typed post-delivery claim handling and criticality authorization.
Stage 4C supplies synthetic sensors and bounded passive/active collection.
Stage 4D supplies pure assessments, provenance grouping and diagnostics.
Stage 4E connects the Stage 3 scheduler to live sessions and internal
outcomes. Stage 4F makes those outcomes inspectable and validates the
pipeline through representative synthetic runs.

Fixtures assume modeled lane scopes, synthetic position and coverage,
experimental sensor quality and identity provenance. No mechanical crash
physics or field credential system is involved. Unknown shared lineage
can cause false corroboration. Thresholds, sensor error, independence
assumptions, audit selection, contention and feedback magnitude require
future evaluation across seeds and wider workloads. Stage 6 should retain
independent truth labels and measure both accurate and missed or falsely
corroborated claims, abstention, query overhead, safety delivery and the
behavioral feedback path. Parameter generation for alpha, beta, K and
initial reputation, and any machine or deep learning choices, remain with
the project owner. Stage 5 requires separate approval. These results
validate simulator implementation on the tested fleet.
