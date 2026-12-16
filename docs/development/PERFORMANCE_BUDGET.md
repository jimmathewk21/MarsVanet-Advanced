# Stage 5 performance and measurements

## Stage 7J integrated portable decision

Run `python -B -c "from scripts.evaluate_stage7j import main; main()"` for
the matched service, interruption and handover scenarios. Run
`python -B -c "from scripts.benchmark_stage7i import main; main()"` for
the independent timing fixture. The Stage 7J grouped p99 results were
0.361 ms for authorized routine availability (120 records), 6.693 ms for
modeled handover (12 moves), and 107.475 ms for a 32-subject channel rebind
(12 cycles). The benchmark began with about 1.13 GiB of available host memory.
Combined grouped CPU in the traffic pairs rose about 13.6% legacy and 4.3%
adaptive. The existing cold-start, multi-worker memory and native network
limitations still apply. The release matrix preserves distinct clocks,
workloads and compliance states. [Stage 7J budget decisions](STAGE7J_PORTABLE_ACCEPTANCE.md#performance-acceptance)

## Stage 7I portable security overhead

Run `python -B -c "from scripts.benchmark_stage7i import main; main()"`.
The host was Windows 11 build 26300 with CPython 3.12.7, 16 logical CPUs and
2.11 GiB available RAM at the start. The gate timings use valid fixture
requests and verified private loopback traffic. Stage 7H used the same
handover and rebind workloads and launch form for the timing comparison.

| Metric | Samples | p50 / p95 / p99 |
| --- | ---: | --- |
| Local dashboard context check | 4,000 | 2.9 / 3.0 / 4.6 µs |
| Outbound 12-row snapshot scope check | 4,000 | 2.8 / 2.9 / 3.1 µs |
| Outbound routine scope check | 120 | 1.4 / 1.9 / 3.9 µs |
| Receiver frame authentication | 120 | 6.7 / 11.8 / 13.0 µs |
| Receiver cache admission | 120 | 17.5 / 22.6 / 49.6 µs |
| Prepared routine record to authorized availability | 120 | 152.4 / 266.2 / 325.7 µs |
| Prestarted grouped modeled handover | 12 | 3.678 / 21.943 / 21.943 ms |
| Authorized 32-subject recovery on a healthy group | 12 | 107.112 / 110.358 / 110.358 ms |

The 4,000-call dashboard and snapshot checks each used .016 s of measured
process CPU, near the Windows CPU timer granularity. The 12-key grant index
held 728 bytes plus references to existing keys. The warmed worker used
24.78 MiB working set and 15.08 MiB private commit in the publication fixture.
The process was reaped and there were no new frame fields. Routine encoded
records peaked at 531 bytes, with 893.1 framed bytes per exchange on average
and 3,666 framed bytes for the initial 12-row snapshot. A mis-scoped request
is rejected before it contributes to the queue or frame-byte count.

Stage 7H's lightweight grouped handover and healthy-group recovery p99 were
15.640 ms and 109.543 ms. Stage 7I remained within 250 ms and two seconds on
those portable paths. The short tail cohorts are sensitive to scheduling.
Stage 7I did not repeat the standard-entry cold comparison or larger memory
cohorts. The Stage 7H cold-worker handover miss, independent and two-group
memory violations, inconclusive healthy one-vCPU budget, publication-only
250-subject scale, and unmeasured native wire overhead remain open.

The matched legacy/adaptive packet runs had identical full simulator status,
reports and per-pair serving counters against the transport-off runs. Safety
delivery was 2,503/2,525 and 2,617/2,636; flood denial was 18,795/19,200 and
18,788/19,200. Scope checks add no computation to the default packet path.
[Validation scope](../research/STAGE7I_PORTABLE_SECURITY.md)

## Stage 7H portable scale and worker placement

The Windows 11 build 26300 host ran CPython 3.12.7 on 16 logical Intel CPUs
with 15.69 GiB RAM. Available memory was 2.54 GiB at the start and 2.14 GiB
at the end of the main benchmark. The driver checks a 512 MiB availability
floor before a cohort and bounds its workload to 24 checkpoints and 45 seconds.
Short-window host CPU busy was 11–41% in the initial two transport cases.
These batches run unpaced. CPU time at sub-tick duration and tail differences
under host contention are descriptive.

```powershell
python -B -m scripts.benchmark_stage7h
python -B -c "from scripts.benchmark_stage7h import main; main(['--timing-only'])"
python -B -c "from scripts.benchmark_stage7h import main; main(['--checks-only'])"
```

The main entry imports the benchmark driver in each spawned process. The
lightweight command imports the driver in the parent only. Both use the same
worker, scope, socket, eligibility and policy code. The 12-subject/three-RSU
publication comparison used the same modeled changes for all placements. At
one checkpoint per simulated second, each enabled placement admitted 288
updates and rejected nine deliberate repeats as duplicates. At four checks
per simulated second there were 72 updates and 216 suppressed refreshes. The
fixture has no actual motion or packet routing during those scope sweeps.

| Placement, 12 subjects and 3 RSUs | Ready to admitted p50 / p95 / p99 (ms) | At four checks/s p99 (ms) | Controller / worker CPU (s) | Queue peak | Incremental private commit (MiB), main / lightweight |
| --- | --- | ---: | --- | ---: | --- |
| Shared process | .030 / .039 / .049 | .119 | <.016 / 0 | 0 | 0.00 / 0.00 |
| One grouped worker | .613 / 1.135 / 1.627 | .490 | .063 / .031 | 4 | 24.71 / 15.25 |
| Three independent workers | .785 / 1.804 / 2.292 | .807 | .047 / .109 | 4 | 73.64 / 44.55 |

CPU is the main checkpoint run's controller time and the worker session time.
The worker interval includes setup and excludes interpreter bootstrap.
Preparation/admission/authorized-read p99 was 31/18/4 µs shared, 56/34/8 µs
grouped and 77/67/14 µs independent. At 12 subjects, the main grouped and
independent fixtures admitted about 3,140 and 2,390 updates per wall second.
These are short synthetic bursts with queue setup outside the throughput window.

| Subjects / RSUs | Placement | Admitted / suppressed | Availability p99 (ms) | Controller / worker CPU (s) | Incremental private commit (MiB) |
| --- | --- | ---: | ---: | --- | ---: |
| 50 / 3 | Shared | 300 / 900 | .070 | .031 / 0 | .04 |
| 50 / 5 | Shared | 300 / 900 | .042 | .016 / 0 | .13 |
| 50 / 5 | Two grouped workers | 300 / 900 | 1.378 | .078 / .063 | 48.88 |
| 100 / 10 | Shared | 600 / 1,800 | .040 | .047 / 0 | .27 |
| 250 / 25 | Shared | 1,500 / 4,500 | .055 | .109 / 0 | .46 |

The shared proxy reached about 12,200 admitted updates per wall second at
250/25, using roughly 73 µs CPU per admitted update including suppressed checks
and duplicate probes. The separate 50-subject/3-versus-5-RSU sweep and
checkpoint-rate sweep help distinguish scope count from publication rate.
Full packet validation used 12 vehicles. Larger proxies apply snapshot and
incremental scope workloads only. Independent scaling stopped at 12/3 for
memory and grouped scaling stopped at 50/5; its private working sets alone
were about 42.8 MiB. Shared testing stopped at 250/25 after covering growth
and change suppression. A 500+ cohort or a larger mobility workload would
need a new bounded workload with a corresponding research question.

The two transported 12/3 placements sent identical bytes. The 288 newly
admitted update values used 31,536 bytes as compact JSON. Including nine
deliberate repeats they sent 144,750 encoded publication bytes and 254,442
framed bytes. Each RSU accounted for 84,814 framed bytes, or about 3.45 KiB
per simulated second. The single grouped worker carried all three scopes;
each independent worker carried one. The initial three snapshots added 4,800
framed bytes. The largest routine encoded message was 489 bytes. Loopback
frame totals include receipts and MAC framing, with setup probes and TCP/IP
headers outside the denominator. Shared mode has no encoded transport.

### Cold and prestarted handover

Each launch form ran 12 actual simulator association changes per placement.
Times are from the association trigger to confirmed modeled policy and
authorized availability, including process start where it occurs.

| Path | Main launch p50 / p95 / p99 (ms) | Lightweight launch p50 / p95 / p99 (ms) |
| --- | --- | --- |
| Shared cache | .279 / .445 / .445 | .157 / .298 / .298 |
| Prestarted group, authenticated new binding | 4.801 / 14.211 / 14.211 | 5.020 / 15.640 / 15.640 |
| Cold independent worker | 584.658 / 709.920 / 709.920 | 159.253 / 177.632 / 177.632 |

The prestarted group itself took **584.6 ms** to start with the main entry
and **176.8 ms** with the lightweight entry. The lightweight idle worker
measured 24.10 MiB working set, 12.52 MiB private working set and 14.79 MiB
private commit before binding. The main cold worker spent 12.7 ms p99 in the
parent's spawn call and 705.1 ms from launch to worker entry. The lightweight
run measured 14.6 ms and 174.0 ms, respectively. Those spans overlap and should
not be summed. The latter includes process creation, Python initialization,
imports and scheduling. A separate `-X importtime` sample attributed 589 ms
cumulative to the benchmark driver, including 439 ms in `backend.core.engine`
and 17 ms in the transport import subtree. It is a diagnostic run, independent
of the wall-percentile intervals. Cold worker initialization was at most .124
ms p99 and the final authenticated clock check at most .478 ms p99. The
connection-to-snapshot-admission interval was at most 1.139 ms p99 on the cold
path, with at most 1.329 ms more to modeled readiness. The data place the
dominant cost before worker entry. The heavy cold Stage 7F baseline of
650.229 ms p99 and the pre-edit repeat of 789.008 ms p99 remain recorded.

The warmed group restored a **32-subject** scope after a channel abort in
107.373 / 109.543 / 109.543 ms across 12 cases, including the retry delay,
fresh authentication and policy reconciliation. Each replacement snapshot
exchange consumed 8,826 framed bytes. The supervisor retired 13 channels
including the final close, and reaped the host process. A group process loss
takes all of its channels offline and needs a replacement group. The 7G cold
recovery result of 719.189 ms p99 remains the separate cold baseline.

### Memory accounting and budget decisions

Windows extended PSAPI counters give resident working set, private resident
working set, private committed bytes and shared commit. Shared commit tracks
commit, not unique physical ownership. Summing working sets counts shared
mappings repeatedly and serves as an upper bound for these measurements.
Compute incremental private commit from the same warmed controller in each
cohort plus its workers. The main three independent workers summed to about
103.3 MiB working set and 64.8 MiB private working set. The lightweight three
summed to 73.4 MiB working set and 37.8 MiB private working set. Both exceed
32 MiB using private residence alone. The main single group measured 34.4 MiB
working set and 21.5 MiB private working set. The lightweight single group's
working set plus controller increase was 24.9 MiB, below the 32 MiB cap even
at that conservative bound. Under tracing at 12/3, retained controller
Python allocations were 22,546 bytes with distribution off and 44,189 shared,
103,984 grouped or 107,094 independent. The grouped worker retained 377,596
traced bytes and peaked at 417,678. All workers were reaped. The main
independent controller returned from 27.58 to 27.44 MiB private commit after
cleanup. [Windows memory counter definitions](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex2)

The explicit encoder preserved the measured wire bytes. Over 600 alternating
trials, p99 fell from 28.6 to 14.1 µs for an incremental update and 214.1 to
88.6 µs for a 12-row snapshot. A follow-up measured 70.7 to 31.9 µs and 334.2
to 142.9 µs under different host conditions. A dedicated idle process per RSU
was rejected as the default lifecycle because it would retain multiple
interpreter heaps. Existing freshness checks and change suppression remain
in use. No raw evidence forwarding or cache validity shortcut was introduced.

Matched packet runs were seed 14, 600 × .1 simulated seconds, legacy and
adaptive. Grouped handover completed 18 and 14 scoped synchronizations.
Legitimate delivery was 3,549/3,584 and 3,697/3,730, with safety delivery
2,503/2,525 and 2,617/2,636. Flood denial was 18,795/19,200 and 18,788/19,200.
Status, full report and counters equaled the distribution-off baselines.
Across two pairs per mode, the grouped incremental combined CPU point
estimates were +9.6–12.2% legacy and +1.1–14.3% adaptive. Combined CPU per
wall second ranged from .96 to 1.02 vCPU on the unpaced mixed workloads.

| Provisional target | Result in the recorded environment |
| --- | --- |
| Routine evidence ≤1 ms p99 | **Passed** for source-bound M3 safety admission through ready check result, .146/.082 ms legacy/adaptive p99 over 600 observations each. Full native evidence pipeline unqualified. |
| Authorized availability ≤50 ms p99 | **Passed** on Windows loopback in the measured 12/3 and 50/5 cases. Native management-link timing remains unmeasured. |
| Healthy handover ≤250 ms p99 | **Passed** for shared, prestarted grouped and lightweight cold portable cases. **Failed** for the main-entry cold independent case. Physical handover is outside the fixture. |
| Scope resynchronization ≤2 s p99 | **Passed** for a 32-subject replacement channel on a healthy group. Native 32-subject recovery remains unmeasured. |
| Incremental CPU ≤25%, healthy pilot ≤1 vCPU | **Passed** the incremental point estimates in matched Windows packet pairs. **Inconclusive** for healthy pilot CPU, given unpaced runs and a 1.02-vCPU point estimate. |
| Incremental retained memory ≤32 MiB | **Passed** for shared and one lightweight group in the local fixture. **Failed** for three independent workers and two main-entry groups on private residence alone. Main-entry single-group unique residence is **inconclusive**. |
| Encoded routine record ≤768 B and mean framed communication ≤32 KiB/s per RSU | **Passed** the modeled routine proxy. Rolling two-second burst and physical wire budgets remain **inconclusive** on this fixture. |
| Native switch mitigation timing and receiver treatment | **Not applicable** to the portable test fixtures. |

## Stage 7G portable recovery

Run `python -B -m scripts.benchmark_stage7g`. On Windows 11 build 26300 with
CPython 3.12.7, the bounded runs used a 12-subject serving snapshot at one
modeled RSU. Warm repair omitted one revision and waited for the following
version to expose the gap. Cold recovery alternated 10 OS terminations of the
benchmark's own worker and 10 graceful worker disconnections. It created a
fresh process, private key and stream for each recovery. The remaining worker
was reaped at shutdown. Warm repair kept the existing authenticated connection.

| Phase from the fault or preceding milestone | Warm p50 / p95 / p99 (ms) | Cold p50 / p95 / p99 (ms) |
| --- | --- | --- |
| Fault injection to detection | .651 / 1.025 / 1.464 | 4.153 / 32.353 / 40.792 |
| Detection to next attempt | 100.538 / 100.815 / 100.816 | 100.565 / 100.850 / 101.575 |
| Cold attempt to authenticated transport and clock check | — | 538.177 / 600.591 / 612.745 |
| Spawn return to first authenticated frame | — | 526.586 / 590.544 / 598.641 |
| Existing connection or cold clock check to snapshot prepared | .283 / .890 / 1.370 | .582 / 1.071 / 1.168 |
| Prepared snapshot to authorized availability | .783 / 1.526 / 1.925 | .746 / 1.200 / 1.417 |
| Receiver availability to confirmed modeled readiness | .769 / 1.312 / 1.328 | .543 / 1.155 / 1.192 |
| Fault injection to confirmed modeled readiness | **103.017 / 105.002 / 105.014** | **667.808 / 714.154 / 719.189** |

Each path restored **20/20** scopes with no timeouts or attempts over two
seconds. Nearest-rank tails are descriptive at this sample size. End-to-end
timing includes detection, retry delay, cleanup needed for reconnection,
process startup, authentication, reconciliation and scope confirmation.
Per-snapshot MAC verification p99 was .076 ms warm and .030 ms cold. The cold
authenticated-connect measurement also includes interpreter and worker startup.
The result is within the provisional two-second target for this Windows
12-subject fixture. Native 32-subject acceptance needs a qualified network,
independent switch and receiver confirmation. A separate persistent startup
failure fixture exhausted three attempts in 301.506 ms and never became
ready. Targeted tests also forced queue exhaustion and a receipt timeout,
then restored via a freshly authenticated stream.

| Resource measure | Warm | Cold |
| --- | ---: | ---: |
| Controller process CPU across setup and measurement (s) | .063 | .172 |
| Measured worker serving-loop CPU (s) | Below timer resolution across 1 exit | .016 across 11 graceful exits |
| Encoded snapshot bytes per restored scope | 3,295–3,645 | 3,295 |
| Framed socket bytes per restored scope | 3,666–4,016 | 3,666 |
| Queue high-water mark / workers reaped | 1 / 1 | 1 / 21 |

The snapshot exchange bytes include the authenticated receipt and exclude the
setup/close probes and TCP/IP headers. The queue exhaustion fixture reached
all 16 queued entries and then rejected the next offer. Worker CPU excludes
bootstrap and has no sample for terminated workers. A separate traced run of
five warm repairs measured 39,203 retained and 83,666 peak Python bytes in
the controller, with 11,519 retained bytes after closing and releasing the
session. The worker traced 18,733 retained and 58,849 peak bytes at close.
Local Windows working sets were 38,699,008 to 38,817,792 bytes for the
controller and 36,597,760 bytes for the traced worker. These are process
working sets without private-page attribution.

Each matched traffic pair used seed 14, the combined scenario, and 600 ×
0.1 simulated-second ticks. Two RSU workers disconnected at tick 180 and
were recovered at tick 190. Both scopes recovered in each mode. Full status,
reports, safety and traffic outcomes matched within each pair.

| Mode | Legitimate delivered / offered | Safety delivered / offered | Flood denied / offered | Controller CPU baseline / faulted (s) |
| --- | ---: | ---: | ---: | ---: |
| Legacy | 3,549 / 3,584 | 2,503 / 2,525 | 18,795 / 19,200 | .859 / .766 |
| Adaptive | 3,697 / 3,730 | 2,617 / 2,636 | 18,788 / 19,200 | 1.188 / 1.188 |

Whole-process memory remains open. The three 7E workers' working sets totaled
about 92 MiB, and 7F's cold handover was 650.229 ms p99 against 250 ms. Stage 7H
should compare shared-process, grouped-worker and independent-process RSUs
under equivalent authorization and failure boundaries. Profile startup
through the first verified frame and keep the full readiness interval in the
denominator.

## Stage 7F portable handover

Run `python -B -m scripts.benchmark_stage7f` on Windows. The recorded run used
Windows 11 build 26300 and CPython 3.12.7. Each paired replay used seed 14,
12 subjects, the combined scenario and 600 × 0.1 simulated seconds. Legacy
used legacy motion and adaptive used the lane model. Each pair compared the
same configuration with coordination off and with an in-process snapshot on
each connected scope change. The benchmark synchronized after each tick and
included reconnects. The safety counts include both controller and peer
delivery. Legitimate traffic includes all non-flood packets in the benchmark.

| Mode | Legitimate delivered / offered | Safety delivered / offered | Flood denied / offered | Counted handovers / incoming syncs | Controller CPU off / on (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy | 3,549 / 3,584 | 2,503 / 2,525 | 18,795 / 19,200 | 14 / 18 | 1.031 / .969 |
| Adaptive | 3,697 / 3,730 | 2,617 / 2,636 | 18,788 / 19,200 | 10 / 14 | 1.484 / 1.344 |

Within one simulated second of direct moves, legacy delivered 20/20 telemetry
and 61/63 safety packets and adaptive delivered 13/14 telemetry and 38/39
safety packets. Each mode denied 320/320 flood packets in that window. All
counts, status and complete replay reports matched their own baseline. One
snapshot was admitted per sync. The 18 and 14 duplicate delivery attempts
were suppressed without a second admission. This is .30 and .23 snapshots
per simulated second across all RSUs. The CPU point estimates stayed below
the provisional 25% increase allowance. Per-tick coordination timing was
below timer resolution in aggregate for legacy and .031 s for adaptive.
The timed comparison retains association instrumentation in both arms and
the CPU differences in this small sample do not establish a speedup.

Wall milliseconds from the modeled association trigger, nearest-rank p50 / p95 / p99:

| Path | Samples | Authoritative update and previous-scope fence | Authorized intelligence | Incoming simulated policy ready | Modeled completion |
| --- | ---: | --- | --- | --- | --- |
| Local legacy | 18 | .008 / .017 / .017 | 1.250 / 3.278 / 3.278 | 1.294 / 3.387 / 3.387 | 1.296 / 3.390 / 3.390 |
| Local adaptive | 14 | .007 / .019 / .019 | .997 / 3.137 / 3.137 | 1.031 / 3.168 / 3.168 | 1.033 / 3.170 / 3.170 |
| Cold same-host worker | 20 | .017 / .027 / .037 | 615.004 / 639.912 / 649.231 | 615.718 / 641.158 / 650.226 | 615.721 / 641.160 / 650.229 |

The local modeled duration was within 250 ms p99. The cold path started
one Stage 7E worker after each of 20 modeled scope changes. It included
process spawn, clock authentication, delivery and the final controller poll.
All 20 requests completed and the cold path exceeded 250 ms p99. Its tails
describe this sample and do not substitute for a warmed cross-RSU workload.
The [7E steady availability measurements](#stage-7e-loopback-publication)
describe a warmed stream for an already granted scope. The 7F completion
metric includes controller fencing, authorized availability and engine policy
projection. Physical 250 ms acceptance is open until live target-rule
confirmation and wireless association evidence are available on qualified clocks.

Cold worker use averaged 456 encoded snapshot bytes and 826 total framed
socket bytes per completed exchange, including the authenticated receipt and
excluding setup, shutdown and TCP/IP headers. Controller process CPU was
.156 s and worker serving-loop CPU was .031 s across the 20 transfers, with
child bootstrap outside the worker CPU interval. The worker working set at
shutdown was 30.3–31.4 MiB per process. In a separate 120-move trace, enabling
the local coordinator added 3,657 retained Python bytes and 58,817 peak
traced bytes over the same move-only baseline, for one subject repeatedly
changing RSUs. Expiry recovery to a fresh in-process snapshot took
.095 / .206 / .208 ms across 20 cases, timed from expiry detection. Transport
failure recovery was checked for correctness with a fresh authenticated stream.
No permanent worker is needed for the default standalone path. Combined
whole-process memory remains an open 7E budget. Stage 7H must compare shared,
grouped-worker and independent-process placements and measure cold and ready
paths separately with equivalent authorization boundaries.

## Stage 7E loopback publication

Run `python -B -m scripts.benchmark_stage7e`. Windows 11 build 26300, CPython
3.12.7 UCRT, 16 logical processors, one controller and three spawned RSU
workers. Each seed-14 combined case ran 600 × 0.1 simulated seconds, sampled
the 12 initially authorized subjects once per modeled second, and did not
pace wall time to match simulated time. Steady waits per frame, burst
enqueues each scope batch and deliberately repeats selected updates, and
recovery omits updates at selected checkpoints before requesting a snapshot.
All forwarding counters matched the transport-off run. A nearby one-second
host sample saw 19.4% CPU busy and 0.99 GiB of 15.69 GiB physical RAM
available. These are bounded local runs under observed host load.

| Mode | Eligible availability samples | Ready → authorized availability p50/p95/p99 (ms) | Controller CPU / RSU CPU (s) | Publication exchanges / duplicates / detected gaps |
| --- | ---: | --- | --- | --- |
| Steady | 331 | 1.805 / 3.957 / 4.723 | 1.219 / .063 | 343 / 0 / 0 |
| Burst | 331 | 1.692 / 4.092 / 5.597 | 1.172 / .125 | 409 / 66 / 0 |
| Recovery | 279 | 1.538 / 3.653 / 4.376 | 1.172 / .078 | 326 / 0 / 18 |

Steady, burst and recovery combined process CPU was 1.281, 1.297 and
1.250 seconds, respectively, versus 1.063 controller-only. This run remained
below the 25% matched incremental CPU allowance even when adding worker CPU.
CPU covers the controller workload with framing and diagnostic samples and
the worker serving loop. Worker process bootstrap is outside that interval.
The 18 snapshot repairs measured .513 / 1.064 / 1.064 ms from gap detection
to availability after snapshot admission. The small repair sample makes its
p99 the largest observed value. Outbound queue occupancy sampled at submission
peaked at 1, 12 and 6, within the 16-entry cap.

| Steady stage | p50 / p95 / p99 (µs) |
| --- | --- |
| Preparation | 21.5 / 49.7 / 69.8 |
| Queue wait | 35.8 / 85.5 / 129.9 |
| Serialization | 45.1 / 75.5 / 97.9 |
| Submission through complete receiver frame | 72.6 / 168.5 / 214.9 |
| Frame authentication | 11.6 / 25.4 / 31.1 |
| Publication decoding | 56.7 / 92.4 / 99.7 |
| Publication validation and cache admission | 24.6 / 38.3 / 47.8 |
| Availability to authorized read | 4.4 / 7.1 / 8.4 |
| Availability to acknowledgement arrival | 71.2 / 139.1 / 188.2 |

The primary denominator includes newly available, authorized routine records.
Initial or recovery snapshots, withdrawals, gaps and duplicates are recorded
separately. The driver stamps readiness after the simulator step at each
sampled checkpoint. Time to that record's preparation includes controller
sequencing behind earlier records. Stage percentiles are calculated separately.
The 7D in-process baseline p99 was 65.1 µs preparation, 34.9 µs admission and
7.6 µs read. It has no separate-process transport. The first Windows clock
probe showed 15.625 ms resolution with `monotonic_ns()`. Final measurements
used `perf_counter_ns()` backed by QueryPerformanceCounter with 0.1 µs reported
resolution in every process. The signed startup clock bracket was 111–271 µs,
a comparison sanity check rather than an error correction. These were
same-host intervals. [Python clock documentation](https://docs.python.org/3.12/library/time.html#time.perf_counter)

Routine encoded updates peaked at **545 bytes**, within the 768-byte budget.
Steady, burst and recovery publication bodies consumed 178,276 / 212,302 /
178,835 bytes. Receipt bodies consumed 79,233 / 93,819 / 75,018 bytes.
Application-level framing and MAC overhead, including the clock headers, was
36,015 / 42,945 / 34,230 bytes. The resulting framed socket-byte totals were
293,524 / 349,066 / 288,083, excluding setup and shutdown probes. Peak modeled
two-second volume was 12,940 framed bytes at one RSU. Native wire-rate and
packet-level budgets still require network measurement.

Separate traced runs measured 667,678 → 738,841 retained Python bytes in the
controller and 20,595 / 16,314 / 5,726 retained bytes in the worker scopes.
This is roughly 114 KB added in tracked allocations, within the bounded
cache/queue/replay budget. Per-process Windows working sets were about
31–34 MiB, including each interpreter. The three standalone worker working
sets summed to about 92 MiB. Whole-process residency would exceed a 32 MiB
increment if counted by that sum. The local measurement has no private-page
breakdown, so it does not certify a combined OS-memory budget. Loopback
availability met the provisional 50 ms p99 target in all three runs. Native
latency, wire overhead, and production resource limits remain unqualified.

The repeat with the two-second idle freshness lease recorded the same sample,
duplicate and gap counts. Ready-to-availability p99 was 5.048 ms steady,
6.271 ms burst and 5.145 ms recovery, with .977 ms snapshot-repair p99.
Matched controller-only CPU was 1.234 s and combined process CPU was
1.391 / 1.406 / 1.344 s. Retained Python allocations increased by about
114 KB across the controller and three workers. These repetitions preserve
the local latency and incremental CPU conclusions without qualifying the
whole-process memory or native wire budgets.

## Stage 7D portable RSU intelligence

Run `python -B -m scripts.benchmark_stage7d` on Windows. The matched seed-14
combined workload used 12 modeled subjects and 600 × 0.1 s ticks. The
baseline had the publisher disabled. The enabled run checked the initially
authorized keys once per modeled second across the serving scopes, including
withdrawals when associations changed. All simulator counters matched.

| Local operation | Samples | p50 / p95 / p99 (µs) |
| --- | ---: | --- |
| Prepare or suppress publication | 720 | 17.7 / 40.2 / 65.1 |
| Cache admission | 340 | 13.0 / 22.5 / 34.9 |
| Authorized cache read | 720 | 2.8 / 5.6 / 7.6 |
| Duplicate admission attempt | 340 | 3.6 / 6.9 / 12.8 |

The controller emitted 340 updates, including withdrawals, over 60 modeled
seconds (5.67 updates/s across the workload). Another 380 checks emitted no
update. All deliberately redelivered messages were suppressed. The encoded
updates were 282–545 bytes against a 768-byte routine encoding budget.

Process CPU was 1.3125 s both off and on in one paired Windows CPython
3.12.7 UCRT sample. Enabled CPU includes admission, redelivery checks and size
diagnostics. Engine-only tick p99 was 5.428 ms off and 5.024 ms on. This sample
does not establish a speedup. Separate Python allocation traces started after
simulator initialization. Retained allocations after collection were 662,451
bytes off and 681,794 bytes on (+19,699 bytes). Peaks were 727,250 and 994,294
bytes and include benchmark sampling and encoding allocations.

Cache availability is an in-process measurement. Encoded size excludes
transport framing and is not wire traffic. Inter-process, native cross-RSU
and production-scale availability and overhead remain unmeasured. Existing
budget thresholds and their measurement boundaries remain in force.

## Stage 7C portable enforcement

Windows 11 build 26300, CPython 3.12.7 UCRT. Compared the engine from
`git show 535dc43:backend/core/engine.py` loaded in a separate module in the
same process with the current engine. Each pair ran 600 × 0.1 s steps of the
combined simulator scenario, legacy mobility for legacy trust and lane_v2
for adaptive trust. Swapped the before/after order for seed 31. Measured CPU
with `time.process_time()` around the steps and p99 (600 samples, rank 594)
with `time.perf_counter_ns()` per step. All per-run traffic and enforcement
counters matched. Run `python -B -m scripts.check_replay` for the independent
status and report fingerprints.

| Trust / seed | Process CPU before → after (s) | Tick p99 before → after (ms) |
| --- | ---: | ---: |
| Legacy / 14 | .9062 → .8438 | 3.667 → 3.459 |
| Legacy / 31 | .8438 → .8281 | 3.599 → 3.267 |
| Adaptive / 14 | 1.2031 → 1.1719 | 3.560 → 3.605 |
| Adaptive / 31 | 1.3906 → 1.2188 | 4.925 → 3.978 |

The first timing pass overlapped the full regression and saw tick p99 outliers
up to 143.5 ms before and 764.9 ms after. The short repeat above ran under lower
host contention. Neither pass establishes a production performance guarantee.
In separately traced seed-14 runs from the first pass, garbage-collected retained
Python allocations were 711,497 → 712,476 bytes (legacy) and 863,886 → 862,689
bytes (adaptive). Peaks were 744,299 → 744,735 and 911,493 → 910,210 bytes.
Start `tracemalloc` before constructing the engine and collect after the steps
while retaining the simulation to reproduce this measurement.

An installed M2 meter decision measured 5.30 / 9.50 / 14.80 µs p50/p95/p99
in 4,000 local calls with V07 associated, no static rule, and the M2 meter
deadline at 10 s. The same packet's preview including projection took
7.80 / 12.00 / 16.70 µs. These timings cover modeled policy resolution, not
observation-to-ready native evidence, adapter delivery or switch enforcement.
Native Linux, cross-RSU availability, actual meters and production scale remain
unmeasured. The Stage 7 budgets retain their original measurement boundaries.

## Stage 5C checkpoint

Windows 11 26300, CPython 3.12.7 UCRT AMD64, GenuineIntel family 6 model 183
with 16 logical processors. Seed 14, built-in lane mobility, 12 vehicles,
combined workload, 600 ticks at 0.1 simulated seconds. Sampled 120 status
reads at five-tick intervals. Single short process sample with other
workspace activity possible.

| Comparison | Tick p50 / p95 / p99 milliseconds | Status p50 / p95 / p99 milliseconds | CPU seconds |
| --- | --- | --- | --- |
| Legacy | 2.911 / 5.489 / 6.731 | 1.328 / 1.714 / 2.063 | 1.938 |
| Adaptive | 2.113 / 4.561 / 5.513 | 1.034 / 1.902 / 2.095 | 1.578 |

Use the 100 ms simulator step and observed p99 headroom to check whether the
opt-in calculation keeps the representative workload responsive. Measure
incremental overhead on paired runs. Keep evidence and caches bounded,
exclude fitting from runtime, and verify no change in modeled traffic when
collecting candidate results. This is a provisional workload envelope.

## Stage 5I paired validation

Run `python -m scripts.benchmark_stage5` on Windows 11 26300 with CPython
3.12.7 UCRT. Each pair used adaptive enforcement, 12 modeled vehicles,
600 × 0.1 s built-in mobility ticks, default radio-loss probability and a
status read per five ticks. The table reports microseconds unless indicated.

| Seed and workload | Update p50 / p95 / p99 | Regional publication p50 / p95 / p99 | Selected capture and encoding p50 / p95 / p99 | Tick p99 off → on (ms) | CPU off → on (s) |
| --- | --- | --- | --- | --- | --- |
| 14 normal | 47.4 / 87.0 / 108.0 | 12.0 / 16.6 / 16.6 | 70.9 / 109.2 / 121.0 | 3.748 → 4.846 | .922 → 1.016 |
| 14 combined | 49.8 / 97.0 / 120.8 | 12.8 / 18.2 / 18.2 | 76.6 / 125.0 / 142.6 | 5.445 → 6.931 | 1.688 → 1.797 |
| 31 normal | 46.3 / 83.2 / 108.3 | 12.6 / 18.1 / 18.1 | 67.9 / 105.9 / 115.3 | 2.993 → 4.596 | .813 → .938 |
| 31 combined | 47.0 / 87.3 / 111.4 | 12.6 / 16.1 / 16.1 | 65.2 / 114.5 / 130.9 | 5.261 → 6.148 | 1.641 → 1.641 |

There were 1,398–1,404 updates, 12 regional publication samples and 120
projection samples per enabled run. The regional tail estimates are coarse
at that sample size. The selected state added 945–1,366 JSON bytes, and the
observed tick p99 stayed below 7 ms. Saturated fleets and fitted-forest
latency were outside the measurements.

| Seed and workload | Safety delivered / sent in both cells | Throughput in both cells (bit/s) | Delivered modeled bytes in both cells |
| --- | --- | --- | --- |
| 14 normal | 2,625 / 2,636 | 129,984 | 974,880 |
| 14 combined | 2,617 / 2,636 | 186,030 | 1,395,228 |
| 31 normal | 2,615 / 2,639 | 129,971 | 974,780 |
| 31 combined | 2,604 / 2,639 | 186,370 | 1,397,772 |

Modeled offered bytes were identical. Combined-workload M2 detection, first
M3 metering and M2 block occurred at 0.3, 1.0 and 11.3 simulated seconds
in both cells for both seeds. No benign vehicle tick had active throttling.
At 60 s routine behavior was available for 12/12 vehicles in each enabled
run. Alpha and Beta RF inference counts were zero, and fitted-model coverage
was unavailable. Stage 4 contention still applies to opted-in M4. Queued
packet delay is unavailable.

Run `python -m scripts.benchmark_stage5 --memory --ticks 120` for the separate
traced seed-14 combined pair. Retained traced Python allocations were
669,530 → 706,956 bytes and peak allocations were 727,846 → 764,970 bytes.
Tracing affects timing. This short sample does not measure browser heap,
OS working set, or long-duration memory behavior.

Chrome 158 on Windows exercised saving, reset, selection, fallback rendering
and leaving the tab. Selected state updated in 501 ms. There was no
horizontal overflow at 320, 390, 1024 or 1440 CSS pixels.

## Stage 6 exploratory measurements

The [closure benchmark table](../research/STAGE6_CLOSURE.md#recorded-computational-benchmarks)
consolidates workload-specific CPU, traced memory, local availability and modeled
transport measurements with their collection boundaries. Native transport and
production behavior remain outside this budget.

Shadow p99 from eligible routine observation through authorized in-process
read was 115.9–132.0 µs over the four base cells. The separate 128-identity
presence proxy measured 550.8 µs p99 and 1,077,020 peak traced bytes.
Scope and transport limitations are in the [Stage 6 report](../research/STAGE6_PROTOCOL.md).

The Stage 6 joint follow-up used 25.625 CPU seconds for its timed 36-cell
matrix. Worst per-cell p99 was 152.4 µs for evidence processing and
154.6 µs for authorized in-process availability. The synthetic portable
inference fixture measured 7.5 µs p99 for supported inputs and 3.6 µs
for abstentions. The [follow-up report](../research/STAGE6_PROTOCOL.md#joint-follow-up-results)
records sample counts and distinguishes the fixture from fitted inference.

The [threshold and M4 follow-up](../research/STAGE6_THRESHOLDS_M4.md)
used 48.41 process CPU seconds for 16 reputation cases, excluding a
separate memory trace. Worst observed per-cell p99 was 135.1 µs for
evidence computation and 139.5 µs through scoped in-process availability.
The 54 M4 assessment cells used .64 CPU seconds. Pure assessment
added no result packets. Native cross-RSU transport is still unmeasured.

The [recurrence and dependency milestone](../research/STAGE6_RECURRENCE_DEPENDENCY.md)
used 23.41 CPU seconds for six runs. The worst per-cell p99 was 385.0 µs
for evidence processing and 391.2 µs through the authorized local read.
The bounded dependency gate measured 15.3 µs at worst per-fixture p99,
separately from assessment. It generated no result packets.

The [causal diagnostic](../research/STAGE6_CAUSAL.md#presence-staleness-and-expense)
measured at most 186.6 µs p99 for evidence computation and 192.2 µs p99
through in-process availability across the measured case cells. The
active M4 fixture added 1,273 modeled application bytes per case.
