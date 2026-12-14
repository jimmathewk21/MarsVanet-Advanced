# Stage 6 research closure

**Status as of 14 December 2026.** Exploratory research is conditionally closed at
`28f2a97`, the verified direct successor of `3b950ae`. The bounded experiments
reached their stopping criteria and yielded no eligible candidate. Keep the
current serving policy, the existing M4 implementation, and the Stage 5 research
interfaces. Scientific confirmation, fitted-model evaluation, and native network
validation remain open. Calibration and final held-out allocations remain sealed.

## Serving configuration

| Status | Mechanisms and boundaries |
| --- | --- |
| Default | M1 rule evaluation is enabled and requires a matching enabled rule. The bundled example is inactive. M2 retains its rate detector, meter and timed block. M3 uses the legacy physical plausibility and deterministic reputation policy on a fresh default run. Existing forwarding and safety exceptions apply. |
| Optional serving and observation | The existing deterministic adaptive M3 is selectable in the Control Center and uses the configured regional profiles. Structured Stage 2 traffic evidence, the Stage 3 behavioral doubt observer and scheduler, and Stage 4 live M4 require their existing opt-ins and eligibility gates. Opted-in M4 uses bounded passive-first sessions and defaults to grouped Method C. Research callers can explicitly select unweighted Method A or trust-weighted Method B. Dispositions are advisory and supply no direct reputation or forwarding action. |
| Optional shadow research | Stage 5 computes candidate Alpha, Beta, K, initial or restored reputation, and evidence confidence alongside the chosen serving policy. Its authorized read is scoped to the current serving RSU. The dashboard displays the selected subject. Independent incident inputs require admission and compatible exposure. Candidate regional Beta retains its deterministic fallback. Optional portable inference requires an eligible supplied artifact and support checks. Stage 6 supplies no fitted artifact. |
| Evaluated without promotion | Retain the Stage 5 deterministic reference and joint configurations as comparison tools. No joint configuration qualified to replace enforcement. Keep the bounded recurrence recovery hold, M4 three-group quorum, installation attestation, and source/condition dependency gate offline. Preserve the experiment code and results for reproducibility. |

M1–M3 do not wait for M4 or optional inference. Scenario truth stays in offline
evaluation. See the [operating handover](../development/HANDOVER.md),
[default trust settings](../../README.md#trust-and-mobility),
[live M4 contract](../methodologies/M4_LIVE_HYBRID_VERIFICATION.md), and
[Stage 5 decision register](DECISION_REGISTER.md).

## Consolidated findings

| Investigation | Result and scope |
| --- | --- |
| Pilot and stress | In 16 base and 18 stress cases, adaptive and adaptive-with-shadow matched traffic and classification counts. Candidate enforcement did not improve safety delivery or first mitigation timing. Both base combined seeds had 148/150 alerted attack-source ticks and 0.3 s onset-to-first-mitigation. The five exploratory exports contained 300 windows (291 benign, seven attack-exposed, two mixed) and no parameter targets. Aggregate traffic included flood payload, so higher aggregate throughput did not establish legitimate service benefit. [Protocol and pilot](STAGE6_PROTOCOL.md#6b6i-exploratory-results-and-limits) · [Machine record](stage6-results/pilot.json) |
| Joint Alpha/Beta/K optimization | All eight joint configurations tied the Stage 5 reference on paired traffic and alert counts across the 36-cell matrix. Combined-seed flood-payload denial was 92.708% and 92.750%, respectively, with zero paired difference. The 45 s endpoint censored release. The predeclared improvement criterion was unmet. [Joint results](STAGE6_PROTOCOL.md#joint-follow-up-results) · [Machine record](stage6-results/joint.json) |
| Causal diagnostics | Applied parameters, reputation and confidence diverged while scores hit the floor and the actual meter tiers matched. M2 supplied an overlapping timed block. Longer follow-up separated release clocks, and owner-specific counts distinguished M2 and M3. The moderate/intermittent replay changed score trajectories without yielding a delivery advantage. No enforcement wiring defect was found in these traces. [Diagnostic](STAGE6_CAUSAL.md#why-the-joint-configurations-tied) · [Machine record](stage6-results/causal.json) |
| Methodology and Stage 5 ablations | With 4,800 modeled flood packets offered in each seed, M2 alone delivered 763/764 across seeds 81/82, deterministic adaptive M3 alone 495/491, and M2 plus M3 296/293. M2's rate response and M3's physical-evidence reputation were complementary for this workload. The inactive-rule default matched M2+M3 with adaptive selected. A source-specific M1 rule used prior source knowledge and yielded zero deliveries. Removing only structured Stage 2 publication removed audit eligibility in the low-doubt fixture while preserving all 6,224 application bytes. Stage 5 one-factor ablations exercised confidence, evidence quality, stability and behavior formulas. Fitted regional-only Alpha, weighted audit pooling and continuity-only scoring lacked supporting inputs in those traces. An exact returning modeled identity restored aged state in a separate control. A plausible alias inherited no score. [Methodology isolation](STAGE6_CAUSAL.md#independent-and-combined-contributions) · [Stage 5 ablation records](stage6-results/pilot.json) |
| Reputation recovery | In the 110 s extension, joint-8 released M3 5 s earlier in both seeds and joint-1 released 10.0–10.5 s later than the Stage 5 reference. M2 released 26.3 s after cessation in every case. Matched safety and telemetry deliveries were identical across configurations within each seed. Offered recovery service stayed below the caps. [Recovery follow-up](STAGE6_CAUSAL.md#targeted-recovery-window-follow-up) · [Machine record](stage6-results/recovery.json) |
| Threshold-sensitive evaluation | In the intermittent workload, joint-8 cut faithful-window restriction from 127.5/118.0 s for serving adaptive to 40.5/35.0 s. It denied 128,000 and 126,976 fewer flood bytes in seeds 81 and 82 (9.77 and 9.69 percentage points). The Stage 5 reference shared that denial loss. Matched safety and legitimate deliveries were identical for serving adaptive and the candidates. Legacy restricted most and cost eight legitimate transfer packets in seed 81. Restriction time, association opportunity and actual delivery measure different outcomes. [Threshold results](STAGE6_THRESHOLDS_M4.md#threshold-sensitive-results) · [Machine record](stage6-results/thresholds.json) |
| M4 witness independence | The existing grouped method corroborated 3/6 false and 3/3 true cases in the witness fixture set. Three-group quorum gave 2/6 and 1/3, and installation attestation gave 1/6 and 2/3. Both still accepted coordinated false testimony from separately attested installations. Known common lineage and relays already collapse to one eligible root. Reputation weighting changed evidence mass and left the example verdicts unchanged. [Witness results](STAGE6_THRESHOLDS_M4.md#m4-witness-findings) · [Machine record](stage6-results/witnesses.json) |
| Recurrence-aware recovery | The existing adjacent-invalid statistic can remain zero for separate invalid episodes interrupted by eligible faithful checks. The bounded recovery hold captured those patterns but added 8.5–27.0 s of restriction during faithful windows across four matched comparisons. Safety and legitimate service delivery were equal within each pair. A denial gain appeared only in one sparse-coverage seed. The hold failed the no-worse-faithful-restriction criterion. [Recurrence results](STAGE6_RECURRENCE_DEPENDENCY.md#recurrence-recovery-and-service) · [Machine record](stage6-results/recurrence.json) |
| Evidence dependency | In a separate ten-fixture set, the source/condition gate reduced false corroboration from 3/6 to 1/6 and genuine corroboration from 3/4 to 1/4. The true denominator includes one no-observation fixture. The gate withheld reports with known common sources or physical conditions and still corroborated hidden coordination when both domains appeared separate. [Dependency results](STAGE6_RECURRENCE_DEPENDENCY.md#dependency-and-regional-findings) · [Machine record](stage6-results/dependency.json) |
| Regional evidence | Synthetic controls demonstrated scoped and delayed admission, root deduplication, covered zero, supported recurrence and staleness. The complete-coverage case yielded .676 weighted recurrence and .70 mean severity. Unknown coverage and stale evidence yielded no supported rate. These fixtures do not identify regional attack rates, independently supervised policy parameters, or a mapping to the approved regional Beta terms. No external dataset was imported. [Regional inputs](MATHEMATICAL_SPECIFICATION.md#stage-6-regional-beta-candidate-input-contract) · [Evidence review](STAGE6_CAUSAL.md#regional-evidence-sources-and-adjudication) |

**Verified implementation properties.** Retained state and observation admission are
bounded in the tested paths. Shadow publication preserves the tested enforcement
counts and exposes ready values to authorized in-process consumers. Exact modeled
identity restoration, unknown coverage and expiry have separate outcomes. The
confidence quantity ages and is bounded by evidence support and K in the sampled
runs. It has no calibration as a probability of truthful reporting or innocence.

**Preliminary findings and limits.** The paired experiments establish specific
threshold, recovery and defense interactions under modeled exposure. The run is
the independent unit. Two seeds and small, deliberately chosen witness fixtures
do not support population efficacy rates, confirmatory intervals or field claims.
Authenticated witness identity establishes who submitted a report. Evidence
independence depends on how the observations were generated and can be undermined
by shared source, shared physical conditions or coordination even across distinct
trusted installations. With indistinguishable runtime inputs, the tested assessor
cannot resolve hidden coordination. Checker plausibility, a scenario label and
sender intent are separate quantities. No operational superiority for adaptive
reputation, regional intelligence, or ML has been established.

## Recorded computational benchmarks

Times are from separate archived workloads. Evidence update starts at an eligible
observation and ends when computation completes. Scoped availability continues
through local snapshot publication and an authorized in-process read where that
instrumentation is present. Entries are worst per-cell p99 unless a range is
shown. CPU is process time over the specified run set. Python memory is a separate
trace, with retained bytes after collection where recorded. It excludes the OS
working set and browser heap. The M4 pure-assessment timings have separate entry
and exit points from trust update timings.

| Workload | Recorded CPU and latency | Separate memory or transport measurement |
| --- | --- | --- |
| Pilot and scope proxy | Four base cells per mode. Process CPU per cell ranged .375–.625 s adaptive, .469–.625 s legacy, .438–.719 s shadow, and .422–.656 s simulation-only candidate. Scoped-read availability p99 ranged 115.9–132.0 µs for shadow and 121.3–147.5 µs for candidate. The separate 200-update proxy reached 156.7 / 286.8 / 550.8 µs presence-and-publication p99 at 12 / 48 / 128 identities and 3 / 6 / 12 scopes. | Proxy peaks 108,020 / 411,268 / 1,077,020 traced bytes. The proxy used two modeled regions and no network. [Pilot and scale](STAGE6_PROTOCOL.md#result-availability-and-scale) |
| Joint search and portable fixture | 25.625 CPU s for 36 cells and 38,007 publications. Update 152.4 µs, scoped availability 154.6 µs. A separate 16-tree synthetic kernel measured 7.5 µs supported and 3.6 µs abstention p99. | Reference trace 944,776 peak and 29,132 retained bytes. No extra protocol traffic, fitting, or inference queue measurement. [Joint benchmarks](STAGE6_PROTOCOL.md#joint-follow-up-results) |
| Causal and recovery | About 37.0 CPU s for 62 primary cases plus .94 s for two audit controls, excluding trace writing and traced memory. Update 186.6 µs, scoped availability 192.2 µs. The six longer recovery cases used 10.016 CPU s and measured 152.1 µs scoped availability. | Separate causal trace 629,119 peak and 15,587 retained bytes. Active M4 collection used 1,273 additional delivered application query/reply bytes in each of two matched cases. [Causal measurements](STAGE6_CAUSAL.md#presence-staleness-and-expense) · [Recovery measurements](STAGE6_CAUSAL.md#targeted-recovery-window-follow-up) |
| Threshold and witness studies | 48.41 CPU s for 16 cases and 41,012 publications, with 135.1 µs update and 139.5 µs scoped availability. The separate 54-cell M4 study used .64 CPU s over 3,456 pure assessments and measured 739.8 µs grouped assessment p99. | Trust reference trace 1,170,416 peak and 32,690 retained bytes. M4 traced attestation peaked at 8,024 bytes. Pure assessment added no result packets. [Threshold and M4 measurements](STAGE6_THRESHOLDS_M4.md#computational-results-and-reproducibility) |
| Recurrence and dependency | 23.41 CPU s for six new recovery cases and 30,587 candidate publications, with 385.0 µs update and 391.2 µs scoped availability. Ten M4 fixtures used .109 CPU s across 640 pure assessments, with 419.0 µs assessment and 15.3 µs separately timed gate p99. | Separate evidence probe 20,520 peak and zero retained bytes. Gate-only trace 1,648 peak bytes. Neither study added result packets. [Recurrence and dependency measurements](STAGE6_RECURRENCE_DEPENDENCY.md#expense-validation-and-reproduction) |

The [Stage 5 performance record](../development/PERFORMANCE_BUDGET.md) separately
records tick cost, dashboard encoding and payload size. Assessing a synthetic
claim, reading a local snapshot and transmitting a packet are different
measurements. Actual cross-RSU publication, native Linux network performance,
fitted-model queue latency and production-scale behavior remain unmeasured.

## Criteria for reopening research

| Open item | Evidence or decision required to reopen |
| --- | --- |
| Independent recurrence profiles | Freeze independently reviewed episode boundaries, frequency, severity, observation coverage and observation periods spanning initial behavior, mitigation, release and subsequent behavior. Include faithful, intermittent and sustained recovery controls. Blind adjudication to MarsNet outcomes and record uncertainty and omitted opportunities. |
| Legitimate service demand | Obtain independently justified or observed recovery-era service demand and association opportunities. Predeclare the workload and separate attempted, associated and delivered traffic, modeled radio loss and policy loss. Retain matched primary controls and the no-worse-denial gate. |
| Regional attacks and observation coverage | Acquire independently adjudicated and deduplicated events with compatible regional exposure, delay, coverage, staleness and uncertainty. Agree units and definitions for `A_r`, `O`, `P`, and `E` and any mapping to the existing formula before calibration. Preserve covered zero and unknown separately. |
| M4 source and condition independence | Obtain trusted source, capture and physical-condition provenance that can support separate roots or identify dependencies. Predeclare true, false, unknown, conflicting, relayed and coordinated controls. Require no loss of genuine support under the frozen comparison and do not count abstentions as correct negatives. |
| Candidate eligibility | Freeze the comparator, scopes, objectives and resource ceilings before collection. Meet the existing safety, legitimate-service, mitigation, recovery and denial screens together. Show the prespecified benefit on independently adjudicated exploratory groups and quantify uncertainty at run level. Any live promotion needs separate authorization. |
| ML training | Require enough independent groups with justified targets or an approved target-generating objective for Alpha, Beta and K, baseline benefit, documented preprocessing, threshold and abstention checks, and training/calibration partition isolation. An attack label alone supplies no policy target. |
| Held-out confirmation | Select an eligible candidate first. Freeze policy, metrics, acceptance rules and scenario/seed grouping before opening calibration and final sets at their respective stages. Keep the final allocation sealed until the frozen candidate and calibration are complete. No new candidates or metrics selected on final results. |
| Native Linux and networking | Obtain an authorized isolated testbed and the tooling, instrumentation and workload limits below. Reopen the native validation track independently of candidate selection. Keep results unavailable until observed. |

## Native Linux validation checklist

**Status.** Windows native SUMO passed in the recorded regressions. The Linux
Mininet-WiFi, Open vSwitch (OVS) and Ryu integration remains pending. The existing
Linux benchmark adapter covers selected historical M1–M3 trials. It does not
provide a native inter-RSU deployment of the Stage 5 scoped publication contract.

1. Provision an authorized, disposable Ubuntu VM or isolated host with no
   external workload targets. Use the MarsVanet-Advanced checkpoint and a fresh
   artifact directory. Prerequisites are an approved kernel/network privilege
   boundary, Mininet and Mininet-WiFi, working OVS/OpenFlow 1.3, a compatible
   Ryu and eventlet environment, SUMO with TraCI and `netconvert`, a versioned
   Python environment, and packet and resource measurement tooling. Record the
   source hash, kernel and package versions, clock source and uncertainty,
   hardware and load, topology, mobility provider, enabled protections, seeds,
   workload phases and limits. The validation assumes tooling is preinstalled.
2. On the future testbed, run these non-privileged preflight and compatibility
   checks from the repository root with the interpreters used by the benchmark
   runner and app. The Ryu executable should be on PATH for the version probe.
   If `traci` is resolved through `SUMO_HOME`, record that path and use the app's
   native smoke to verify the effective import.

   ```bash
   uname -sr
   /usr/bin/python3 --version
   /usr/bin/python3 -B -c 'import mininet, mn_wifi; print(mininet.__file__, mn_wifi.__file__)'
   ovs-vsctl --version
   ovs-ofctl --version
   ryu-manager --version
   sumo --version
   netconvert --version
   python3 -B -m research.benchmarks.compatibility
   python3 -B -m unittest discover -s tests/integration/benchmarks -q
   RUN_NATIVE_SUMO=1 python3 -B -m unittest tests.native.test_sumo_native -q
   ```

3. Once authorized for runner-owned virtual networking, follow the [existing
   Ubuntu trial runbook](../../research/benchmarks/README.md#ubuntu-live-trial).
   Start with one repetition of the baseline forwarding and topology smoke and
   then run only the documented applicable defense cases. Verify DPIDs, expected
   OVS ports, associations and OpenFlow version before interpreting traffic.
   Use matched phases and seeds. Capture controller decisions, barrier
   acknowledgements and receiver observations separately. Confirm the expected
   M2 meter/block and M3 tier/recovery transitions with actual traffic evidence,
   the safety forwarding contract and legitimate delivery. If a topology or
   controller lacks a mobility schedule, its result leaves handover untested.
4. Treat native handover and cross-RSU publication as separate requirements.
   For handover, require an actual association change, preserved authorized
   reputation continuity and rejection of stale or out-of-scope data. For
   publication, first require an authorized native transport and instrumentation
   that correlate the same result generation at eligible observation, local
   compute completion, send, receive and successful remote authorized read.
   Record clock uncertainty, timeouts, retries and drops. Measure CPU, peak and
   retained memory or working set with definitions, p50/p95/p99 for processing,
   queueing and end-to-end availability, offered and delivered bytes, safety
   packet delivery, legitimate throughput and applicable denial and release
   metrics. Keep host/switch measurements distinct from modeled bytes. A local
   read, a SUMO handover, or an OpenFlow barrier is insufficient evidence for
   remote availability, physical handover, or packet-level enforcement,
   respectively.
5. Accept the scoped validation only when the intended topology, treatment,
   evidence clocks, forwarding, safety, meter behavior and recovery are verified
   against the declared baseline. For publication require correct authorization,
   freshness and measured delivery at the remote consumer without making
   protections wait. Set workload-specific numerical acceptance limits from a
   matched native baseline before evaluating any candidate. Report unsupported,
   censored or instrumentally unresolvable measurements as unavailable and
   retain the underlying logs and manifests. Larger and production workloads
   remain distinct from this initial testbed validation.

## Stage 7 readiness

The paragraphs below record the Stage 6 closure assessment. The subsequent
[Stage 7A architecture](../architecture/STAGE7_DISTRIBUTED_NETWORK.md) and
[roadmap](../development/STAGE7_ROADMAP.md) record the approved Stage 7 title,
the completed planning scope and the implementation gates. Stage 6 reopening
criteria remain applicable.

The available architecture handbook (*MarsNet 3.0 Architecture and Research
Handbook*, p. 35, “Roadmap and Sources”) defines work through Stage 6 and lists
later topics including identity-ledger exhaustion, short candidate deadlines,
safety contention, feedback loops and undetected collusion. The repository's
[implementation plan](../development/IMPLEMENTATION_PLAN.md) covers Stage 5,
and the [Stage 6 mandate](../../MARSNET_STAGE6_AUTONOMOUS.md) reserves Stage 7
for separate approval. These records do not assign approved Stage 7 objectives
or acceptance criteria. Confirm the applicable roadmap and obtain approval
before beginning implementation.

| If the approved Stage 7 scope includes | Stage 6 dependency |
| --- | --- |
| Engineering that preserves the current serving contracts | Conditional closure supplies the baseline. Independent field evidence, ML, held-out evaluation and native networking can remain parallel validation tasks unless the approved scope depends on them. |
| Promotion of a recovery policy, a new M4 verdict rule, regional adaptation or ML | The corresponding independent evidence and selection/confirmation gates above are blockers. None of the tested alternatives supplies a basis for promotion. |
| Native deployment, interoperability, cross-RSU timing or field performance claims | The corresponding isolated native validation, transport instrumentation and, for field claims, independent field evidence are prerequisites. Windows SUMO and in-process measurements leave those claims open. |

## Evidence and handover

Reuse the run records linked above. The [protocol](STAGE6_PROTOCOL.md),
[causal report](STAGE6_CAUSAL.md#decision-and-reproduction),
[threshold report](STAGE6_THRESHOLDS_M4.md#computational-results-and-reproducibility)
and [recurrence report](STAGE6_RECURRENCE_DEPENDENCY.md#expense-validation-and-reproduction)
retain reproduction commands, workloads and fingerprints. The last executable
milestone recorded 377 Python tests with Windows native SUMO enabled, 134
historical Python tests, 31 JavaScript tests and four matching replay hashes.
Closure consolidates these records without rerunning the experiments.
