# Stage 7J portable release acceptance

## Decision

**Portable milestone complete. The supported Windows standalone application
passes portable acceptance.** The assessed release is source startup with the
shared-process simulator and 12-vehicle traffic workload. Grouped and
independent loopback workers remain optional research configurations with
their documented resource and isolation limits. Native Stage 7 qualification
and integrated acceptance remain open. The evaluation started from clean
`0e02245`, the direct Stage 7I successor of `d3f9c08`. Stage 7J adds an
evaluation runner and documentation. The application code comes from that
checkpoint.

The project evaluates programmable logical policy, rate mitigation, physical
plausibility, and opt-in claim verification in a reproducible VANET simulator.
One authoritative controller owns policy, vehicle security state and RSU
ownership. It can publish scoped summaries to local caches or authenticated
same-host workers. Recovery requires current ownership and authorized
snapshot admission. The simulator keeps timed mitigation, independent budgets
and priority safety exceptions on the serving path. Stage 3 scheduling, M4
advisories and Stage 5 research use their existing eligibility and separation
contracts. [Architecture](../architecture/STAGE7_DISTRIBUTED_NETWORK.md)

## Integrated results

The Stage 7J runner uses built-in mobility, seed 14, three RSUs and 600 steps
of 0.1 simulated seconds. Legacy uses legacy mobility and adaptive uses
`lane_v2`. Compare distribution-on and distribution-off **within** each mode.
The two mode rows use different mobility implementations, so the table
cannot isolate the effect of trust mode across rows. Legitimate traffic here
means all non-flood packets. Safety is a subset with a separate denominator.
Flood denial counts offered floods that were undelivered for any reason.

| Scenario and mode | Legitimate delivered / offered | Safety delivered / offered | Flood denied / offered | Modeled handovers | Failed plausibility checks / M2 blocks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Normal, legacy | 3,562 / 3,584 | 2,509 / 2,525 | No offered floods | 14 | 0 / 0 |
| Normal, adaptive | 3,706 / 3,730 | 2,625 / 2,636 | No offered floods | 10 | 0 / 0 |
| Combined, legacy | 3,549 / 3,584 | 2,503 / 2,525 | 18,795 / 19,200 | 14 | 90 / 1 |
| Combined, adaptive | 3,697 / 3,730 | 2,617 / 2,636 | 18,788 / 19,200 | 10 | 113 / 2 |

The normal scenarios had zero M1, M2 block or meter drops. The combined
scenario offers flood traffic and physically implausible safety reports.
The bundled example M1 rule stays inactive. The combined legacy and adaptive
runs recorded 9,024 and 11,200 M2 temporary-block drops, and 5,353 and 6,493
meter drops across owners. The totals are simulated packet observations. They
provide no field estimate of detector accuracy or unnecessary restriction.

For each combined-mode outage case, two independent publication sessions
disconnect after the step at tick index 180 and recover after the step at
index 190. All four scopes reported `restored / CONFIRMED`. Full simulator
status, reports and safety matched separate publication-off partners. A
second matched workload used prestarted grouped handover synchronization and
completed 18 legacy and 14 adaptive scopes, including coverage re-entry.
Status, reports and safety again matched the respective baseline. Modeled
mitigation expiry, independent meter continuity and stale acknowledgements
were checked separately by the handover and recovery fixtures.

M4 used the existing delivered-claim and passive/active verification tests,
including unauthorized handoff, duplicate evidence and the documented
coordinated false-corroboration case. Windows SUMO drove the simulator's
mobility and test association. The selected SUMO tests exercised defense
continuity, live M4 reconnect and the dashboard's M4 projection. No SUMO
result establishes wireless association, actual OpenFlow or receiver-observed
network behavior.

## Methodology contribution and research readiness

| Layer | Established contribution and limit |
| --- | --- |
| M1 logical policy | Matching enabled rules impose explicit decisions and precedence. In the historical two-seed Stage 6 isolation fixture, a rule with prior source knowledge stopped every offered flood. A disabled example rule provides no default detection contribution. |
| M2 traffic intelligence | Observed rates, bounded evidence, timed meter and block respond to the modeled flood workload. Stage 6 M2-only runs delivered 763/764 floods out of 4,800 offered in each seed. M2 release timers and protection are independent of M3 and M4. |
| M3 plausibility and reputation | Motion and safety checks affect deterministic trust, meter decisions and recovery. In the same historical ablation adaptive M3 alone delivered 495/491 floods. M2 and M3 combined delivered 296/293. These are workload-specific complementary effects. The fresh default stays legacy. |
| Doubt scheduling | Stage 3 queues eligible, bounded advisories and authorized claim requests. Historical removal of structured Stage 2 inputs removed low-doubt audit eligibility while leaving all 6,224 application bytes delivered in that fixture. Audit eligibility and forwarding are separate. |
| M4 semantic verification | Delivered typed claims, provenance, passive-first and bounded active evidence support advisory outcomes. Historical grouped-method tests corroborated 3/6 false and 3/3 true cases. Additional experimental dependency checks also lost true decisions and still missed hidden witness coordination. |
| Stage 5 and regional intelligence | Opt-in research publishes scoped candidate Alpha, Beta, K, score, confidence and fallback. Synthetic fixtures establish admission, exposure accounting, staleness and scope. Evidence confidence is uncalibrated and regional rate/parameter effectiveness remains open. |
| Stage 7 distribution | Scoped publication, epochs, leases, warm resync and rekey support authorized availability without driving policy. Matched traffic provides service-parity evidence in the tested cases. It gives no independent efficacy attribution to distribution. |

Stage 6 is conditionally closed. Joint Alpha/Beta/K variants tied paired
enforcement despite different score trajectories, saturating tiers and an
overlapping M2 block. In threshold-sensitive runs joint-8 cut restriction in
faithful windows while denying about 9.7 percentage points less flood traffic
by bytes. Combined safety and legitimate deliveries did not improve under
that trade-off. The recurrence hold added faithful-window restriction and
failed its selection criterion. Regional inputs lack validated exposure and
label support. Witness identity does not establish evidence independence.
Future confirmatory comparisons and any fitted model require independent
labels, adjudication and eligible separated evaluation. Sealed allocations
and the serving choice are preserved. This record supports bounded simulation
and engineering claims for a research report. Scientific superiority and
field generalization remain open. [Stage 6 findings, methods and machine records](../research/STAGE6_CLOSURE.md)

Early Stage 1 baseline and mobility evidence, Stages 2–3 observation and
scheduling validation, Stage 4 claim and witness fixtures, and Stage 5
shadow implementation remain attributable to their original checkpoints.
The original Mininet/OVS study is historical research on its recorded setup.
Its results do not qualify the current native Stage 7 stack. [Early validation and stage history](../progress/MARSNET_3_PROGRESS.md) · [General review and validation](../progress/REVIEW_AND_VALIDATION.md) · [Original research evidence](../research/ORIGINAL_REPOSITORY.md) · [Stage 5 handover](HANDOVER.md)

## Requirements traceability

| Requirement and implementation | Acceptance criterion and evidence | Result and limit |
| --- | --- | --- |
| Standalone Windows, `main.py`, launcher and `backend/api` | Built-in operation, assets, supported run/configuration/rule/report workflows, startup from two working directories and optional imports blocked. `test_startup`, `test_http_api`, JavaScript dashboard tests. | **Passed** for workflow and HTTP contracts. The live visual check is recorded separately below. |
| M1 matching, M2 rate mitigation and M3 physical checks, `backend/security` and engine | Preserve precedence, independent budgets, timed block expiry, safety gates and matched packet/replay results. Enforcement, handover and HTTP tests and Stage 7J traffic. | **Passed** in portable fixtures. Native switch and receiver enforcement deferred. |
| M2 structured evidence and Stage 3 doubt | Bounded freshness, provenance, optional evidence and scheduler admission without policy dependence. Stage 7I full suite, M4 handoff tests and historical Stage 2/3 controls. | **Passed** for the modeled and documented eligibility path. |
| M4 claim and verification | Explicit eligibility, authorized passive/active collection, provenance, advisory classification and duplicate rejection. `test_m4_live_verification`, handover fixture and Windows SUMO. | **Passed** for the implementation contract. Resistance to coordinated false testimony is **partially validated**. |
| Stage 5 trust research and regional intelligence | Opt-in, scoped, separate serving state, exact modeled identity continuity, expiry and deterministic fallback. `test_stage5`, `test_rsu_intelligence`, Stage 6 historical ablations. | **Passed** for infrastructure. Candidate superiority and independent regional effectiveness are **inconclusive**. |
| Publication and authorized availability | Reject mismatched grants, unauthorized snapshots, stale evidence, wrong class and incomplete catch-up. Authenticated read in local and same-host process fixtures. | **Passed** for scoped Windows cache and loopback. Cross-host availability and deployment credentials deferred. |
| Ownership, mobility and handover | Preserve one current scope, fence prior epochs, keep meter/reputation state and confirm modeled policy. Handover and SUMO tests, grouped matched runs. | **Passed** for modeled ownership and continuity. Standard-launch cold timing **failed** its budget. Physical association and switch fencing deferred. |
| Recovery and reconciliation | Bounded attempts, recover authorized snapshot, reject obsolete state after restart and keep serving independent when publication fails. Recovery suite and matched outages. | **Passed** for local publication recovery. Durable prior authority state and enforcement during actual controller loss deferred. |
| Scalability and resource usage | Bounded publication, process and queue measurements against recorded budgets. Stage 7H controlled cohorts. | **Partially validated**. 250/25 shared and 50/5 grouped are intelligence proxies. Multi-worker memory failures remain open. |
| Portable security and identity | Exact dashboard browser context, trusted direct local clients, authenticated directional messages, separate scopes and no automatic alias trust. Stage 7I matrix, current targeted API/authority/group cases. | **Passed** for the supported portable boundary. Optional ecosystem advisory matching is **inconclusive**. Privileged host, compromised authority and Byzantine operation are **outside supported scope**. |
| Reproducibility | Frozen seeds, scenario details, test commands and expected fingerprints at the validated checkpoint. | **Passed** for the recorded environment. Benchmark wall percentiles depend on host scheduling. |

The receiver uses authenticated, directional sequences and independently
checks cache scope and expiry. The sender checks grant membership before
encoding. Handover separates epoch fencing from readable data and modeled
policy confirmation. Grouped channels are logically isolated within one
process trust and failure domain. Direct localhost clients remain trusted.
Portable coverage retains the Stage 7I request body and concurrency tests,
replay tests, credential hygiene and cleanup. The tested CPython 3.12.7 build
predates upstream fixes. No installed dependency advisory scanner was
available. Operational deployment requires patch and dependency review.
[Portable security validation](../research/STAGE7I_PORTABLE_SECURITY.md)

## Performance acceptance

The current grouped loopback benchmark uses 120 routine publications and
12 handover and recovery samples per path. The earlier 7C/7H measurements
stand on their own workload definitions. Simulated timing, local processing,
same-host authenticated transport and native wire timing have distinct
boundaries. The reported percentiles from 12 samples describe the sampled
tail. No sums across unrelated experiments are used for compliance.

| Approved budget | Evidence | Decision |
| --- | --- | --- |
| Routine evidence ≤1 ms p99 | Stage 7H source-bound M3, 600 samples per mode, legacy/adaptive p99 0.146/0.082 ms. Stage 7C isolated M2 policy decision 5.30/9.50/14.80 µs p50/p95/p99 over 4,000 calls. | **Passed** for measured routines. Full native evidence and decision-to-switch/receiver gates deferred. |
| Authorized availability ≤50 ms p99 | Stage 7J 0.176/0.277/0.361 ms prepared routine record to authorized availability, 120 reports. Cache admission p99 29.9 µs. Stage 7H report contains preparation and authorized read measures. | **Passed** for Windows loopback. Physical cross-RSU latency deferred. |
| Healthy handover ≤250 ms p99 | Stage 7J warm group 3.512/6.693/6.693 ms. Stage 7H shared 0.445 ms p99 or better and lightweight cold 177.632 ms. Standard-launch cold was 709.920 ms p99, with earlier Stage 7F 650.229 ms. | **Passed** for the measured prestarted/shared and lightweight cold paths. Standard-launch cold **failed**. Physical handover deferred. |
| Authorized 32-subject resync ≤2 s p99 | Stage 7J grouped rebind 106.673/107.475/107.475 ms, 12 samples. Stage 7G measured cold 719.189 ms p99 for a separate 12-subject fixture. | **Passed** for the tested healthy-group channel rebind. Native recovery deferred. |
| ≤25% added process CPU and healthy pilot ≤1 vCPU | Stage 7J grouped controller/worker CPU 0.734/0.047 s legacy and 1.109/0.016 s adaptive. Combined 0.781/1.125 s vs controller-only 0.688/1.078 s (about +13.6%/+4.3%). Unpaced wall windows 0.787/1.137 s. Stage 7H pilot samples included a point over 1 vCPU. | Incremental **passed** within the tested pairs. Healthy one-vCPU pilot **inconclusive**. |
| ≤32 MiB combined incremental retained memory | Stage 7H single lightweight group plus controller working-set increase ≤24.9 MiB by conservative sum. Three independent workers and two standard-launch groups exceeded 32 MiB in private residence alone. Stage 7H includes traced allocations and cleanup evidence. | **Passed** for shared and one measured lightweight-group configuration. Multi-worker arrangements above **failed**. |
| ≤768 encoded bytes per routine record, cache and queue bounds | Stage 7J 531 B max encoded, 893.1 B mean framed and 8,826 B per recovered 32-subject snapshot exchange. Thirteen channels retired and the group process reaped. Stage 7H healthy queue peak four and the overflow test exercised the 16-entry sender cap. Stage 7D enforces 128 subject and 32 regional entries per cache. | **Passed** for recorded encoded and enforced portable bounds. The 4 MiB accounted-state target, broader concurrency envelope and 64 KiB/2 s burst need dedicated qualification. Physical ≤32 KiB/s per-RSU wire budget deferred. |
| ≤100 ms from commit to switch confirmation and receiver treatment | No Stage 7 native switch or receiver timing evidence. Exploratory Stage 6 time to first modeled mitigation was 0.3 simulated seconds in two base combined seeds, using a different time origin. | **Deferred** for native acceptance. |

Stage 7H measured shared intelligence at 250 subjects / 25 RSUs and grouped
intelligence at 50 / 5. The 50 / 5 proxy completed and crossed its memory
budget. Full traffic remained at 12 vehicles. Current lightweight worker
working set/private commit was 24.57/14.91 MiB in the routine fixture. Physical
wire overhead remains unmeasured. [Timing definitions, allocation traces and historical profiles](PERFORMANCE_BUDGET.md)

## Validation and reproduction

The recorded environment was Windows 11 build 26300, CPython 3.12.7, Node.js
24.16.0, and Eclipse SUMO 1.27.1 with its bundled tools. The interpreter is
identified for reproduction of this run. Use a patched interpreter for
subsequent operation and review optional dependencies before deployment.

- Use a full checkout and a supported, patched Python 3.10 or newer. The
  standalone application and Python tests use the standard library. No `pip`
  installation, frontend build, VM, WSL, Docker or external broker is required.
  Node.js is optional for the JavaScript tests. Use the bundled Windows SUMO
  tools with `sumo` and `netconvert` on PATH or a configured `SUMO_HOME` for
  the optional Windows mobility tests. [Startup guide](../../README.md#installation-and-startup) · [SUMO configuration and reliability](../progress/SUMO_RELIABILITY.md)
- Start at the repository root with `python main.py` or `START_WINDOWS.bat`.
  Use `python main.py --no-browser --port 8765` for manual navigation to
  `http://127.0.0.1:8765`. A fresh run uses legacy trust and built-in mobility.
  The selected startup tests use isolated settings and explicitly block
  optional worker and Linux networking imports. The local API also supports
  `localhost` at the listener port. [Dashboard and API guide](../USER_GUIDE.md)
- The Stage 7I consolidated Python suite returned zero for 421 tests, with
  Windows SUMO enabled. It remains applicable at the verified checkpoint.
  The overlapping Stage 7J rerun passed 107 Python tests including three
  Windows SUMO cases and 31 JavaScript tests, with zero failures and skips.
  All four replay fingerprints matched. A second full discovery run was
  omitted because Stage 7J left the executable application unchanged and the
  identified integration paths were covered by the targeted rerun.
- The live dashboard visual check is **inconclusive**. The local server
  returned live state, and the isolated Edge session failed to initialize
  its renderer. Browser-control tooling was unavailable. The HTTP contract,
  startup, assets and dashboard JavaScript checks supply the applicable
  standalone workflow evidence.

```powershell
python -B -c "from scripts.evaluate_stage7j import main; main()"
python -B -c "from scripts.benchmark_stage7i import main; main()"
python -B -m scripts.check_replay
node --test tests/frontend/test_dashboard_ui.js
$env:RUN_NATIVE_SUMO = '1'
python -B -m unittest -v tests.integration.test_startup tests.integration.test_http_api tests.unit.test_enforcement_boundary tests.unit.test_rsu_intelligence tests.unit.test_intelligence_transport tests.unit.test_handover tests.unit.test_rsu_recovery tests.unit.test_rsu_worker_group tests.unit.test_m4_live_verification tests.unit.test_stage5 tests.native.test_sumo_native.NativeSumoIntegrationTests.test_native_handovers_do_not_reset_defense_state tests.native.test_sumo_native.NativeSumoIntegrationTests.test_live_m4_session_survives_native_reconnect_and_resets_on_provider_change tests.native.test_sumo_native.NativeSumoIntegrationTests.test_m4_dashboard_projects_native_scenario_and_clears_provider_generation
```

The runner prints JSON to standard output. Expected replay fingerprints at
seed 14 are listed below. Keep individual command exit codes when running
these in a wrapper. The benchmark uses the lightweight launcher to avoid
importing the experiment driver in each Windows worker.

| Trust and record | SHA-256 |
| --- | --- |
| Legacy status | `cfaf6538a82af365dd4bfc736a4897e9dedf8aad6a0e6040280896a16f341a2e` |
| Legacy report | `72035284d38c3ab9aec2d630cf88b6b36652867b841ea92078cbd33d06585de9` |
| Adaptive status | `0c57132ad02fda4c89bd8cb486e3d92af801848490831e86fb7e79c84c8c6ff6` |
| Adaptive report | `e2365e2068c6e450479125bafca954a01820e73a45ca5221784374f6c04e6ca9` |

## Native acceptance and remaining work

1. **Portable blockers.** None identified in the supported Windows scope.
   The live visual observation and optional research performance limitations
   retain the statuses stated here. No executable defect correction was
   needed for Stage 7J. Estimated work for confirmed blockers is 0 days.
2. **Native integration, 13–27 focused engineering days.** After direction
   and the existing 6 GiB host gate, qualify the isolated Linux guest, kernel
   and Mininet-WiFi, Ryu/OpenFlow, OVS, and deployed authentication. Verify
   switch rules and meters, receiver-observed outcomes, wireless ownership
   fencing and meter continuity, physical cross-RSU latency, wire overhead,
   failure recovery, actual controller loss and durable verified pre-crash
   security state. Measure native CPU, memory and scale before integrated
   acceptance. The estimate assumes the documented first isolated baseline
   and excludes waiting time, production hardening and a new durable-state
   architecture if that requires separate approval. [Native roadmap](STAGE7_ROADMAP.md) · [Testbed gate](STAGE7B_TESTBED.md#execution-checkpoint)
3. **Optional standalone usability and packaging, 2–5 days.** An isolated
   browser workflow, updated operator walkthrough or release packaging can
   be scoped independently. The evidenced source startup is already usable.
4. **Scientific confirmation, 10–25 engineering days after independent
   inputs are available.** Prioritize adjudicated labels and exposure,
   threshold/recovery trade-offs and correlated witness evidence. Data
   collection, ethics review and calendar lead times are separate.
5. **Research publication preparation, 5–10 days.** Package traceable
   experiment manifests, prerequisite versions, figures and a limitations
   section for bounded simulation claims. Native or scientific confirmation
   claims depend on their own results and are outside this estimate.

These are engineering planning ranges in focused days. They do not estimate
elapsed execution time and do not authorize a new stage. The powered-off
testbed was untouched throughout this milestone.
