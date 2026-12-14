# Stage 6 causal and contribution diagnostics

## Design recorded before running

The read-only checkpoint is `9a262d6`. Its 36 completed cells stay in the
prior archive. This is a targeted diagnostic on the same exploratory seeds
81 and 82. The training, calibration and confirmatory groups remain sealed.
The run unit for comparisons is a matched seed, workload and period.

1. Reconstruct only the reference and two existing configurations at opposing
   corners of the published grid, `joint-1` and `joint-8`. In the same
   45-second experiment, sample applied Alpha, Beta, K, confidence, score,
   the M3 confirmation flag, the selected source's meter tier, policy owner
   and actual drop outcomes. Separate attack, tail and baseline. Measure
   score motion and policy differences independently from packet delivery.
2. On the combined trace, compare all M1–M3 protections with each one
   disabled, plus all-disabled and single-mechanism controls. The existing
   explicit M1 rule scopes V07's synthetic UDP flow. Include both all-on
   with the rule inactive and the existing no-rule pilot reference. This
   distinguishes static knowledge of the source from dynamic detection.
   No changes to application configuration or live policy.
3. Use two targeted behavior probes. The first replays the same violation
   phase then continues legitimate activity to 110 seconds, with a separate
   M2-off comparison. It tests recovery censoring and compares the defense
   release clocks. The second inserts short runs of moderate speed-report
   errors at separated points in a 75-second otherwise normal run. It tests
   temporal checks, intermittent recurrence, and prior recovery with no UDP
   flood signal. Record the checker verdict rather than assuming the scheduled
   report error always survives into an eligible violation. Normal walking
   of the same modeled vehicles keeps handover and address history observable.
   Compare the existing adaptive policy, the shadow calculation, and two
   candidate settings already selected for diagnosis.
4. Use existing isolated M4 fixtures for active corroboration, conflicting
   observations, and false reports from apparently independent witnesses.
   Use the same delivered claims with M4 active, without the live M4
   consumer, and without the scheduler while retaining the observer and
   event transport. For the no-consumer control, explicitly submit the same
   still-authorized criticality handoff through the scheduler interface
   because the live adapter normally forwards it. Use the low-doubt audit separately so
   a criticality grant cannot impersonate the audit route. Count delivered
   application bytes, terminal outcomes, and query cost. Semantic outcomes
   remain advisory. They do not stand in for a forwarding effect.
5. Use existing targeted regional, identity, sparse/stale and native handover
   checks and record what they cover. The controlled regional streams can
   show coverage and staleness without supplying field attack rates. Identity
   continuity tests are modeled identity checks. They do not establish
   whether a real adversary can obtain a new identity. Compare exact return,
   new modeled alias with the same pose, and return after history expires.

Use at most two seeds per forwarding cell and the predefined fixtures for
semantic tests. The matrix has no new parameter values. Measure separate
timing for computing and retrieving a candidate in-process, plus CPU,
packet bytes, and a short separate traced sample for memory. Reuse the
portable model fixture from the previous milestone. Native cross-RSU
publication remains a separate measurement. Any failure in default
protection parity blocks the milestone.

## Regional evidence sources and adjudication

- The existing synthetic fixture provides an explicit event ledger, modeled
  coverage, and independence groups. It tests admission, deduplication,
  changes in regional evidence, and stale or absent coverage. A configured
  fixture event is experimental truth, with access confined to offline scoring.
- VeReMi offers externally generated simulated message/receipt logs with
  separate labeled truth. Its Extension adds sensor error and pseudonym
  changes. A small, predeclared, group-disjoint import could test label
  alignment, overload and evidence eligibility independently of MarsNet.
  Reception logs alone do not identify every observation opportunity. Their
  simulated scenario frequencies provide no field attack-rate estimate.
  [VeReMi dataset documentation](https://veremi-dataset.github.io/veremi)
  [VeReMi Extension](https://veremi-dataset.github.io/veremi-extension)
- USDOT's Safety Pilot Model Deployment recorded field V2X messages and
  infrastructure data. It could inform exposure and coverage if observation
  opportunities, equipment availability and receiver records can be aligned.
  Its catalog does not establish an independently adjudicated regional attack
  series. Unlabeled or unobservable intervals must not be counted as attack-free.
  [USDOT Safety Pilot data catalog](https://data.transportation.gov/Automobiles/Safety-Pilot-Model-Deployment-Data/deww-aa3r)
  [USDOT field deployment description](https://www.its.dot.gov/research-areas/V2X-Deployment/deployment/safety-pilots/)

For an independently adjudicated simulation dataset, freeze scenarios and
sender/receiver opportunity logs first. Keep the generator's truth ledger
separate from runtime. Have reviewers blinded to MarsNet outcomes determine
event type, boundaries and uncertainty from independent sensor roots and
retained reports. Resolve common-cause linkage before deduplication. Preserve
negative observations with calibrated coverage, plus unknown and censored
intervals. For field data, require compatible authorization, collection
coverage, independently corroborated ground observations, and uncertainty
review. Keep exact identity histories in the governed research environment.

No external dataset was downloaded, imported, or used for fitting. None
supplied field attack evidence and a compatible coverage denominator for
MarsNet. The runtime fallback stays in place.

## Why the joint configurations tied

The targeted replay reproduced the prior 350/4,800 and 348/4,800
delivered-flood counts for seeds 81 and 82 across the reference and both
grid corners. The candidates genuinely differed. Reference Alpha varied
from .0990 to .1304, compared with fixed .12 for joint-1 and .0848–.1409 for
joint-8. Beta ranged .02–.03, .02, and .02–.04 respectively. The traces
used K ranges 3–10, 3–5, and 5–10. All three fell to score zero at 9.5 s.
At 45 s the retained score was .155–.192 and candidate confidence was
.841–.904. These values reached the running candidate and the scoped
publication path.

All three reached the same actual M3 meter tiers at 6.5, 7.5 and 8.5 s
(500, 200 and 100 kbps). M2 entered its meter at 5.3 s and its timed block
at 16.3 s. In seed 81 the active M3 budget accounted for 2,671 exhausted
packet attempts, M2's meter for 562, and the M2 hard block for 1,216 flood
attempts. The same counters held for seed 82. The matching tier transitions,
floor saturation and static token-budget rules explain identical delivered
counts despite score and confidence differences. This is genuine parity
within the tested operational envelope. It does not establish that M3 was
redundant or that the candidates would tie near all tier boundaries.

The original endpoint at 45 s censored both release clocks. The 110 s
reference follow-up observed M2 release at 46.3 s and M3 release at 88.0 and
88.5 s, 68.0–68.5 s after attack cessation. The M3 release time was
unchanged when the independent M2 gate was disabled. M3's 100→200→500
kbps recovery tiers were visible. This identifies insufficient follow-up
duration rather than a broken recovery update. The old aggregate metrics
combined meter owners, grouped protection states into a single flag, and
omitted per-report score changes. The diagnostic preserves the old records
and adds applied parameters, confirmation state, timed tier transitions,
owner-specific budget counts and longer observation.

## Independent and combined contributions

The following flood deliveries are out of 4,800 offered packets per seeded
case. M1 treatments use the repository's example rule with explicit prior
knowledge of the modeled source. The default no-rule control matched the
M2+M3 cell.

| Enabled protection | Seed 81 deliveries | Seed 82 deliveries |
| --- | ---: | ---: |
| None | 4,074 | 4,086 |
| M1 only | 0 | 0 |
| M2 only | 763 | 764 |
| Existing adaptive M3 only | 495 | 491 |
| M2 plus existing adaptive M3 | 296 | 293 |
| M1 plus M2, M1 plus M3, or all three with the explicit rule | 0 | 0 |

- **M1 policy.** Static drop precedes M2 observation and dominates this one
  rule-scoped flow. The result measures the effect of prior source knowledge
  and supplies no independent discovery result.
- **M2 rate defense and traffic evidence.** The rate meter and timed block
  reduce offered-flow deliveries independently of physical proof. With M3
  active, the two budgets provide complementary reductions. In the
  low-doubt fixture, disabling only structured Stage 2 publication preserved
  all 6,224 application bytes and removed audit eligibility. This separates
  the evidence publisher from forwarding enforcement.
- **M3 physical plausibility and reputation.** Delivered checks produced the
  expected score changes. Under the severe signal, M3 alone reduced flood
  delivery and contributed in the combined control. M2 and M3 remained
  compatible with the safety forwarding exception. The small differences
  in safety delivery between the unprotected and defended cases are total
  observed results with shared modeled capacity and radio loss.
- **M4 semantic verification.** Active corroboration added 1,273 delivered
  query/reply bytes in each seed compared with a matched admitted claim
  without a consumer. Conflict returned an inconclusive outcome at the same
  transport cost as the retained reports. Two apparently independent false
  witnesses still yielded corroboration. Safety delivery was identical
  across semantic controls at 184/184 for the short cases. An advisory
  outcome did not change forwarding.
- **Doubt-driven scheduling.** With 8 and 9 selected audit opportunities,
  the full low-doubt runs each dispatched two, yielding a contradiction
  and an insufficient-evidence outcome. The no-consumer control still
  admitted audits, with expiry and invalidation accounting and no
  dispositions. The transport-only control preserved claims, with no
  investigation admissions. These fixture probabilities are calibrated
  only for reproducibility and provide no fleet sampling estimate.
- **Stage 5 adaptive architecture.** Score and confidence changes were
  observable. In the moderate/intermittent cases the score minima were
  .260 for existing adaptive trust and .670, .516 and .799 for the
  three isolated candidates, with matched phase delivery counts. Only
  three of 24 offset reports per seed triggered acceleration violations,
  and three nominal reports around transitions also triggered checks.
  The sparse invalid sequence did not reach the confirmation condition.
  These runs exercised legitimate return to service without measuring a
  new mitigation benefit. Shadow and existing enforcement packet counts
  matched. All stage switches remained within the experimental processes.

## Presence, staleness and expense

The 110-second trace passed through loss of association, reconnection,
an RSU-2→RSU-3 handover, and an east→west modeled region change. It retained
the selected vehicle's coherent score trajectory. The controlled identity
fixture restored an exact returning identity's score at .27 with aged
confidence .25. A new alias at the same physical pose was flagged as
possible continuity and inherited no score. Return after history expiry
was provisional. These controls expose the reset opportunity created by
unverified identities without providing a cryptographic identity guarantee.
The regional coverage fixture transitioned from unavailable to covered
zero, then to eligible independent evidence, and finally stale. Together
these checks distinguish no activity from lack of opportunity.

The 62 primary case runs used about 37.0 CPU seconds, plus about .94 seconds
for the two structured-evidence-off audit controls, excluding trace writing
and the separately traced cell. Across 30,648 candidate publications,
per-cell p50/p95/p99 ranges were 41.5–48.1 / 77.8–107.6 / 97.5–186.6 µs
for evidence computation and 42.6–49.3 / 79.9–111.0 / 99.8–192.2 µs
through the serving-scope read. Peak Python traced allocations were
629,119 bytes in the separate ten-second reference sample, with 15,587
retained after collection. The prior bounded portable-kernel fixture
measured 7.5 µs p99 for a supported input, with no fitted inference or
network transport. The causal tests added no adaptive trust application
packets. The M4 query/reply traffic above is modeled network overhead.
Reading a shared result in process is distinct from publishing across
physical RSUs. Native cross-RSU result latency remains unmeasured.

## Decision and reproduction

**A, C and D apply within the tested scope.** Retain the evidence-aware
architecture as an experimental comparison with better threshold-sensitive
recovery and evidence-opportunity evaluation. Keep optional inference and
regional adaptation experimental. The simpler deterministic enforcement
reference provided equivalent measured operational results at lower
computational expense than adding the shadow calculation. No enforcement
wiring defect (**B**) was verified. The experimental metrics lacked causal
resolution and the recovery window was too short. The diagnostic resolves
both without changing mathematical definitions or the serving runtime.

The next research decision is whether independently adjudicated recurrence
and observed exposure support a new candidate with measurable added value.
Use the component-specific measures and uncertainty before reopening search.
No fitted model qualifies. Training, final held-out results and native Linux
networking remain unopened or unavailable.

~~~powershell
python -B -m research.experiments.stage6_causal --output data/traffic_datasets/stage6-causal-reproduction/results.json
python -B -m unittest tests.unit.test_stage6_causal tests.unit.test_stage6_followup tests.unit.test_stage5 -q
python -B -m scripts.check_replay
~~~

The supplemental audit control calls the same `semantic` experiment with
the existing fixture initializer wrapped to set `sim.traffic_evidence = None`
after initialization. It leaves the detector, preprocessing, observer,
scheduler and M4 consumer enabled. The [machine record](stage6-results/causal.json)
contains both seeds and the supplemental controls.

The milestone passed 503 Python tests, including ten native SUMO and 134
historical methodology tests, and 31 JavaScript tests. All four replay
fingerprints matched. No UI or production runtime code changed. Native
Linux networking, a browser rerun, and Graphify regeneration were outside
this validation.

## Targeted recovery-window follow-up

The original 110-second diagnostic followed the reference under two M2
settings. The 45-second reconstruction compared the two existing grid corners
but censored their recovery. Repeat only those three already specified
configurations (`reference`, `joint-1`, `joint-8`) with M2 enabled through
110 simulated seconds. Use the same exploratory seeds 81 and 82, the original
5–20 s exposure interval and the inactive M1 example rule. Cap the follow-up
at six cases. The frozen region, population, radio model and packet schedules
remain the previous workload. The held-out allocation stays closed.

Record first release after cessation and any later reactivation separately
for M2 and M3. Measure the actual rate tier and the previously targeted
vehicle's attempted and delivered safety and telemetry during recovery.
Recovery timing is a valid separate operational policy metric. A clock
difference with identical packet outcomes does not show a delivery benefit.
Report aggregate safety and telemetry as secondary checks. Preserve right
censoring if a restriction is still active at 110 s. No further parameter
values or traffic bursts are introduced.

| Configuration | M3 release after cessation, seed 81 | M3 release after cessation, seed 82 |
| --- | ---: | ---: |
| Reference | 68.5 s | 68.0 s |
| Joint-1 | 78.5 s | 78.5 s |
| Joint-8 | 63.5 s | 63.0 s |

M2 released at 26.3 s after cessation in all six cases. Neither mechanism
reactivated during the remaining observation. Joint-8 cleared M3 five
seconds earlier than the reference in each seed. Joint-1 cleared it
10.0–10.5 seconds later. This is a measured difference in recovery policy
timing. Within each seed, all three configurations delivered identical
traffic counts in every phase. During recovery the target delivered
112/112 telemetry packets in both seeds. Its delivered safety counts
were 316/318 and 318/318, with only modeled radio losses. The ordinary
telemetry load kept below its caps. The clock difference yielded no
observed packet delivery advantage in this workload.

Six cases used 10.016 process CPU seconds in total. The worst per-case
p99 for the existing in-process publication and serving-scope read
instrumentation was 152.1 µs. These samples do not cover a native RSU
transport or an inference worker.

Retain the deterministic serving policy. The follow-up identifies a
recovery-window effect worth preserving as an exploratory metric.
It does not satisfy the original selection gate or justify fitting.
The next useful comparison needs independently justified legitimate
service demand during recovery, plus enough varied evidence to assess a
recovery timing benefit alongside premature release risk. Do not increase
simulated load merely to create a difference.

~~~powershell
python -B -m research.experiments.stage6_recovery --output data/traffic_datasets/stage6-recovery-reproduction/results.json
python -B -m unittest tests.unit.test_stage6_recovery tests.unit.test_stage6_causal -q
~~~

The [machine record](stage6-results/recovery.json) includes independent
release clocks, tier transitions, subject delivery, and source fingerprints.

Follow-up validation passed 15 focused recovery, causal, follow-up and
Stage 5 Python tests. All four replay fingerprints matched. Verified the
archived source and prior-record hashes and the matched delivery counts.
This offline-only milestone did not rerun the full suite, browser, or
native network validation.
