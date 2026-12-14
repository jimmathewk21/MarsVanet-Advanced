# Stage 6 experiment protocol and record

The exploratory program is conditionally closed at `28f2a97`. The
[closure report](STAGE6_CLOSURE.md) consolidates the results and records when
to reopen independent evaluation, fitting, confirmation or native validation.
This protocol and the linked artifacts preserve the original selection rules.

## 6A checkpoint and protocol

Stage 5 was checkpointed locally at `de66a4e`. Its reported benchmark and
validation are in the [performance budget](../development/PERFORMANCE_BUDGET.md).
Readiness repeated four replays and passed eight focused Python and 31 JS
tests. The eight-second paired smoke preserved 360/361 safety deliveries
and 129,400 delivered bytes. No held-out samples were examined.

### Joint optimization follow-up protocol

The follow-up starts from `aff989c`. The experiment varies the existing
individual Alpha gain (0 or .5), individual Beta gain (0 or 1), and the
existing candidate K range (3–5 or 5–10) jointly, with the current Stage 5
settings as the matched control. This is a full factorial over only eight
predeclared configurations. Alpha stays within .01–.33, Beta within
.02–.25, and K within 1–1000. Regional Alpha or Beta fitting is a separate
question. The gains compare policy configurations and supply no per-region
supervision.

Use two exploratory seeds (81 and 82) and two workloads (constrained benign
and combined), 45 simulated seconds per cell, one worker, at most 36 cells
and 2 MiB of measurement records. The attack is active from 5 to 20 seconds
in the combined workload. Inspect eligible-to-authorized-read latency,
evidence processing, CPU, observed payload bytes and separately traced
Python memory for the deterministic reference only. Do not fold tracing
overhead into timed comparisons. Regional incident and RF experiments remain
isolated. No fitting or final held-out evaluation is planned for this pilot.

Compare paired run-level outcomes against the current deterministic
candidate. Reject a configuration if any matched run loses safety deliveries,
loses legitimate payload bytes, increases legitimate-source mitigation,
or extends post-attack throttling. Require zero additional simulated protocol
traffic, and retain the 100 ms tick envelope. Use median CPU across paired
runs with a provisional 25% overhead tolerance for this pilot, and compare
publication p99 against a provisional 1 ms engineering ceiling. Report exact
latencies and dependence on host load. These engineering screens are not
coverage or efficacy claims.

Among eligible configurations, require at least a one percentage-point
improvement in mean attack-payload denial across the two attack seeds, with
no loss of attack-detection recall or increased mitigation onset delay in
either. The recovery comparison uses elapsed time to release mitigation
and recovery credit after attack cessation. Report confidence as bounded
evidence support, with the support cap and useful coverage checks rather than
calibration as a probability of innocence. Record precision, recall, false
alert exposure, CPU and availability as separate outcomes. If candidates
are within one percentage point of each other on denial, prefer fewer
active gain terms and then lower measured CPU.

This exploratory selection cannot establish target independence or a
meaningful RF advantage. A frozen winner could advance to separate
calibration workloads and then group-isolated held-out seeds, subject to
enough independent variation and out-of-support reporting. Reserve seed
ranges 101–120 (training), 121–130 (calibration) and 141–150 (final) as
unexecuted allocation space. Group corresponding workloads, regions and
related runs before preprocessing. No seed reservation by itself establishes
an independent regional label corpus.

This first pilot is exploratory. The independent unit is a seeded simulation
run. Compare modes within the same seed and scenario. The packets, ticks and
windows within a run are correlated. Keep unknown decisions and missing
features in denominators where appropriate. Use paired run differences and
report the range over pilot seeds. Overlapping seeds from published Stage 5
results are useful only for reproducibility.

Hypotheses are that shadow calculation preserves baseline forwarding, that
isolated candidate enforcement may change detection and false mitigation,
and that the bounded calculation remains responsive. The paired estimands
are changes in safety delivery fraction, delivered payload throughput,
source-tick mitigation precision and recall, and time to first observed
mitigation. Record censored times as missing. The primary comparisons are
legacy, adaptive, adaptive with shadow calculation, and a simulator-only
candidate. Stop promotion on any observed safety regression or increase in
benign mitigation. Passing that screen does not authorize live promotion.
Measure timing percentiles separately from case-level effects.

Use two pilot enforcement seeds, two workloads, four modes, 300 ticks per
case, and separate scenario-labeled dataset exports. Four dataset runs
use distinct seeds, 30 simulated seconds each and non-overlapping five-second
windows. These runs are entirely exploratory. Record software identity and
hash every artifact. Fit only after defining independently justified
parameter targets, predeclaring objectives and allocating disjoint training,
calibration and final groups. Keep final results sealed until selection.
Limit the first pass to one worker, 60 simulated seconds per case, under two
minutes of expected compute and 10 MiB of outputs. A pilot parity failure
blocks candidate promotion and triggers diagnosis before expansion.

Regional Beta definitions, independent parameter targets and audit selection
weights are open in the [decision register](DECISION_REGISTER.md). Preserve
the fallback. Packet loss and modeled identity do not stand for field
identity or independent evidence. Native networking remains a separate check.

## 6B–6I exploratory results and limits

| Stage | Result |
| --- | --- |
| 6B | Exported five validated 30-second simulated runs with separate feature and label files, non-overlapping windows, and recorded hashes. The runs cover normal, combined and mixed windows across two built-in mobility models. They are pilot data only. Wider regional splits and a governed target corpus remain open. |
| 6C | Existing focused tests cover scoped admission, deduplication, delay, exposure and modeled handover. No approved units or operational definitions for regional Beta's A_r, O, P and E were found in the approved records. The individual deterministic fallback remains available. |
| 6D | Evaluated model readiness. Fitting and held-out calibration remain unavailable without independently justified Alpha, Beta and K targets. Scikit-learn is also absent from the current interpreter. Existing portable-model tests use explicit fixtures and supply no fitted evidence. |
| 6E | Ran paired normal/combined traces for both seeds across the existing one-factor comparators. Regional Alpha with a fitted model, weighted audit pooling, and continuity-only scoring remain unavailable in these traces. The tested identity restoration and ambiguity contracts remain covered by unit tests. Independent incident separation was maintained in every runtime case. |
| 6F | Ran 16 matched base cases and 18 stress cases. Candidate enforcement lives only in the offline driver. Safety, delay and benign mitigation did not improve. Candidate promotion remains unsupported. |
| 6G | Instrumented eligible observation to authorized in-process read. Tested presence and scoped access at 12, 48 and 128 identities with 3, 6 and 12 serving scopes. The scale proxy has two modeled regions and no network. A larger native radio/RSU experiment and fitted-model queue measurements remain open. |
| 6H | Windows SUMO 1.27.1 tests cover modeled mobility, handover and scoped Stage 5 publication. System32 WSL reports no installed Linux distribution. Mininet-WiFi, OVS and Ryu are unavailable in this environment. |
| 6I | Archived machine-readable metrics and manifests. No held-out, field-validation, or production-readiness claim is supported. |

### Enforcement

Adaptive and adaptive-with-shadow matched exactly in the paired pilot and
stress traffic and classification counts. Safety delivery matched across
all four base modes. The combined cases delivered 1,299/1,310 safety
packets for seed 14 and 1,299/1,313 for seed 31. With capacity and coverage
pressure together, all three tested modes delivered 915/922 and 918/924,
respectively. The 0.25 Mbps benign case showed no active constraint in the
observed traffic, so it provides a capacity-setting comparison only.

Both combined base runs recorded 148/150 alerted attack-source ticks and
100 alert ticks after the attack ended. This gives 98.7% tick recall and
59.7% tick precision in each matched combined case. All modes recorded the
same first mitigation, 0.3 simulated seconds after onset. The 100 benign
mitigation ticks were on the previously active attack source during recovery.
Normal runs and other sources showed zero mitigation ticks. These labels
describe experimental exposure and timing. They do not classify a delayed
recovery policy as a false positive without further analysis.

Candidate aggregate throughput exceeded adaptive by 14,473–15,565 bit/s
in the two base combined runs. The total includes both ordinary and flood
traffic and cannot establish beneficial throughput. Report these differences
as paired effects over two seeds. There is insufficient independent evidence
for a confirmatory confidence interval or efficacy claim. Scores and
confidence at baseline, attack end and recovery end are in the machine record.

### Dataset coverage

The five exports contain 300 windows: 291 benign, seven attack-exposed and
two mixed. Two burstiness values were missing. The other four predictive
columns reported no missing values. The imbalance follows one scheduled source
in a twelve-vehicle simulation and must travel with any derived estimator.
No target labels were supplied. The exploratory run artifacts, including
generated metrics, occupied 955,566 bytes. [Coverage record](stage6-results/coverage.json)

### Result availability and scale

Shadow p99 from observation entry through synchronous snapshot publication
and the serving-scope read was 115.9–132.0 microseconds across the four
base case cells. Isolated candidate p99 was 121.3–147.5 microseconds. The
normal simulation publishes the candidate in process. These runs had no
trained model and exercised no inference wait or physical transport
delivery. Stage 5's separate selected dashboard payload baseline remains
the reference for HTTP encoding. M4 was disabled in the comparative runs.

| Proxy identities / serving scopes | Presence and publication p99 (µs) | Scoped read p99 (µs) | Peak traced bytes |
| --- | ---: | ---: | ---: |
| 12 / 3 | 156.7 | 0.5 | 108,020 |
| 48 / 6 | 286.8 | 0.4 | 411,268 |
| 128 / 12 | 550.8 | 0.5 | 1,077,020 |

The proxy measured 200 updates per scale and timed memory separately.
It exercises fixed-size state and scope checks. It does not vary native
network congestion, region count, or fitted inference workload.

### Reproduction

```powershell
python -B -m research.experiments.stage6_pilot --output data/traffic_datasets/stage6-reproduction
python -B -m research.experiments.stage6_scale
python -B -m research.experiments.stage6_stress
python -B -m research.experiments.export_features --output data/traffic_datasets/stage6-reproduction/datasets/45-mixed --seed 45 --scenario combined --duration 30 --fit-until 5 --attack-start 12 --attack-end 21
python -B -m research.experiments.validate_dataset data/traffic_datasets/stage6-reproduction/datasets/45-mixed
```

The pilot resumes completed enforcement and ablation cells and validates
dataset artifacts before reusing them. The source fingerprint guards against
mixing runner revisions. Timing measurements vary by execution. See the
[pilot metrics](stage6-results/pilot.json), [stress metrics](stage6-results/stress.json),
[scale metrics](stage6-results/scale.json), and [mixed manifest](stage6-results/mixed.manifest.json).
Use the [Linux benchmark runbook](../../research/benchmarks/README.md) on a
supported isolated Linux testbed when Mininet-WiFi, OVS and Ryu are available.

Regression passed 498 Python tests, including ten native SUMO tests and 134
historical tests, plus 31 JavaScript tests. All four existing replay hashes
matched. Resuming the same pilot reused completed runs and revalidated the
dataset artifacts. Browser UI checks were unnecessary for this offline
milestone. Linux native validation and Graphify regeneration were unavailable.

## Joint follow-up results

The 36-cell sweep completed on Windows 11 and CPython 3.12.7. All eight
joint configurations tied the reference on every paired traffic and alert
count. Attack-payload denial was 92.708% and 92.750% across the two combined
seeds, with a paired difference of exactly zero. The combined runs detected
148/150 attack-source ticks, and pre-existing mitigation persisted through
the 25-second recovery observation window. Release times are right-censored.
No previously unexposed vehicle incurred mitigation. The lowest and highest
last recovery-credit scores for the combined workloads were .10 and .28.
That score spread did not lead to earlier release or more legitimate
delivery. All cells had supported behavior for 12/12 vehicles at the end.
The frozen selection is the deterministic reference. Calibration and final
held-out groups remain unopened. No RF training, calibrated parameter
labels, or efficacy superiority claim resulted.

| Metric | Measured range of per-cell p50 / p95 / p99 (µs) |
| --- | --- |
| Evidence update | 43.6–52.6 / 74.1–91.5 / 96.4–152.4 |
| Eligible observation to authorized in-process read | 44.8–53.9 / 76.3–93.8 / 98.9–154.6 |
| Simulation tick | 920.6–1,565.6 / 3,042.4–4,385.3 / 3,891.7–5,892.0 |

The sweep used 25.625 process CPU seconds over 38,007 published-observation
samples. Matched median CPU ratios were .944–1.039 relative to the
deterministic reference. The separate traced reference run reached 944,776
bytes peak and retained 29,132 bytes after collection. No cells added
protocol bytes or ran learned inference. Prior scaling results remain the
larger-population proxy. Training cost and queue/transport latency for a
fitted policy remain unmeasured.

The portable evaluator fixture used 16 trees of depth five and 1,024
samples per input class. Supported input p50/p95/p99 was 5.9/6.1/7.5 µs.
Out-of-support input p50/p95/p99 was 2.3/2.4/3.6 µs. This measures a
synthetic inference kernel without a worker queue, model fitting, or
prediction-quality claims. The regional fixture distinguishes unavailable
coverage, supported zero attacks, supported nonzero evidence, and stale
evidence. With a fixed test-only adjustment of .4 and Beta .10 at
78.56% coverage, gating produced .0600 and weighting .0686. Prefer the
gate as the operational design until supported regional data justify a
mapping or tradeoff. See [regional input definitions](MATHEMATICAL_SPECIFICATION.md#stage-6-regional-beta-candidate-input-contract).

Reproduce the follow-up with an unused results path.

~~~powershell
python -B -m research.experiments.stage6_joint --output data/traffic_datasets/stage6-joint-reproduction/results.json
python -B -m research.experiments.stage6_measure
python -B -m unittest tests.unit.test_stage6_followup tests.unit.test_stage5 -q
~~~

Machine records are [the joint sweep](stage6-results/joint.json) and
[the regional and inference fixtures](stage6-results/followup-fixtures.json).
The native Linux recheck found the WSL binary with no installed distro,
and no Docker, Podman, VMware or VirtualBox CLI on PATH. An authorized
isolated Linux testbed with Mininet-WiFi, OVS and Ryu is still needed.
On that testbed, verify the prerequisites with the import and version checks
in the [native Linux checklist](STAGE6_CLOSURE.md#native-linux-validation-checklist).
Run the existing one-repetition isolated baselines before scoped native validation.
Current native benchmark coverage is M1–M3 and does not demonstrate Stage 5
publication over a physical network.

The [threshold and M4 follow-up](STAGE6_THRESHOLDS_M4.md) tests fixed
recurrent behavior, a controlled recovery service workload, and
coordinated testimony. It retains the serving defaults and records why
neither a reputation candidate nor an M4 safeguard qualifies.

The [recurrence and dependency study](STAGE6_RECURRENCE_DEPENDENCY.md) adds
one gated recovery alternative with sparse observation controls, and
one offline source/condition check. Both failed the frozen criteria.

The [causal follow-up](STAGE6_CAUSAL.md) records the tested reasons for
identical results and the phase-specific evidence to reuse. It retains
the deterministic serving policy and leaves the held-out allocations unopened.

Follow-up validation passed 501 Python tests, including 10 native SUMO and
134 historical methodology tests, and 31 JavaScript tests. All four replay
fingerprints reproduced. The joint artifact's source fingerprint and
unopened confirmation state were verified. Graphify was unavailable.
