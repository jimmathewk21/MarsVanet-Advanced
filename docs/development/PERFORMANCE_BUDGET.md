# Stage 5 performance and measurements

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
