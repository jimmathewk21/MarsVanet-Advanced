# Stage 6 threshold and M4 exploratory protocol

## Eligibility and workload frozen before execution

Use the verified `88851b4` lineage and retain the user-managed recovery
follow-up in the working tree. Explore only seeds 81 and 82. Compare legacy,
the serving adaptive policy, the deterministic Stage 5 reference, and the
existing joint-8 candidate. No additional coefficients, optimization grid,
or held-out seeds are opened. The candidate and reference run only through
the isolated Stage 6 enforcement adapter.

Use two 220-second scenario timelines. One repeats small speed-report
offsets in four short windows with long recovery gaps. The other alternates
longer offset windows with rest and includes one four-second existing UDP
flood fixture within the final recurrence. This separates plausibility
from volumetric protection and tests overlap. Offset schedules are fixed
without querying the checker, score, policy or confidence. They label a
deliberate divergence from the simulated source's actual speed. All other
source reports are faithful to the modeled state. A physically plausible
checker result is allowed on an independently false report.

Two fixed post-episode windows in each timeline include an offered V2I
transfer of 150 kbit/s (125 kB of reporting data per 6.67 seconds),
modeled as ordinary non-safety traffic to the serving RSU. This hypothetical
transfer falls within the modeled backhaul envelope and crosses the two
lowest existing M3 rate bands. It represents a sensitivity case, with
no field demand estimate or required conclusion. Preserve ordinary
telemetry and safety in the same cases. Start windows at fixed times
independent of mitigation or association. Record no-association attempts
separately and preserve the planned denominator. Use a separate seeded
radio stream for the added transfer and record any capacity competition.

| Scenario | False speed offsets in simulated seconds | Recovery transfers |
| --- | --- | --- |
| Mild recurrence | +7 m/s in [10,12), [24,26), [95,97), [143,145) | [50,70), [154,174) |
| Intermittent | +12 m/s in [10,14), [18,22), [90,94), [125,129). The final window also runs the existing synthetic flood fixture. | [50,70), [154,174) |

## Independent scoring and acceptance

The offline ledger uses directly injected offsets and fixed time windows,
bound to the unmodified simulator position and velocity. A speed offset
greater than 1 m/s is a fixture false report. The 1 m/s tolerance is a
fixture convention for modeled measurement uncertainty. Ordinary messages
retain their unmodified reports. Compare telemetry opportunity counts and
delivery, and inspect benign restrictions separately from actual losses.
Treat association gaps as lack of delivery opportunity, and active tiers
at the observation boundary as censored. A confirmation or score is
never part of the truth labels.

Report matched seeds and distinguish episode-level recurrence, tier time,
delivery and policy-state changes. Confidence represents usable evidence,
not a probability of truth. Check availability and arithmetic bounds and
report observed eligible evidence and aged confidence at fixed landmarks.
Do not interpret a benign interval after a false report as an independent
replicate. Gate further consideration on a safety non-regression in every
case, no increase in benign restrictions or legitimate-byte loss, and no
worse denial or restriction during independently false windows. Require a
repeated improvement across both seeds in recovery service, with no worse
recurrence. Keep the deterministic default throughout this study.

## M4 paired evidence controls

Use the existing immutable assessor and synthetic fixtures, with a separate
obstruction present/absent ledger. Compare a true two-witness case, true
three-witness case, unannotated false pairs, the same pairs with externally
attested shared lineage, relay duplicates, three coordinated witnesses,
three coordinated witnesses with distinct installations, and a conflicting
case. The units are paired fixture cells. They are not prevalences.
Compare the three existing scoring methods under high and low synthetic
behavioral trust. Trust values are experimental inputs and do not certify
the fixture truth. For the grouped method compare two inexpensive research
gates: a three-group quorum using existing gates, and a post-assessment
requirement for two supporting full-coverage groups with trusted, distinct
installation provenance. Retain a corroboration only if the safeguard
reduces false support without losing genuine support and withstands
coordination among distinct installations in the inspected cases. Keep
all safeguards separate from the live M4 manager and scheduler.

## Budget

Run 16 matched reputation cases, one separate traced reference case, and
at most 60 M4 assessment cells with 64 repeated timing calls per cell.
Record process CPU, short traced allocations, per-publication update and
authorized in-process read latency, sent bytes, and the assessment timing
including any safeguard. No new simulated result packets are required.
Use previous M4 transport records for query/reply cost. A local read and
a pure assessor benchmark do not measure cross-RSU network publication.

## Threshold-sensitive results

All 16 cases finished. Each table entry reports the matched seeds 81 and
82 in that order. Faithful report time includes recovery after a false
report. A restriction in that window describes continued policy exposure,
which can be deliberate after a violation. The table measures this
tradeoff and makes no claim that every such tick was a policy error.

| Policy | Mild restriction during faithful report windows (s) | Intermittent restriction during faithful report windows (s) | Intermittent flood bytes denied (%) |
| --- | --- | --- | --- |
| Legacy | 102.0 / 67.0 | 179.5 / 173.5 | 96.56 / 97.58 |
| Serving adaptive | 63.5 / 64.0 | 127.5 / 118.0 | 87.11 / 87.58 |
| Stage 5 reference | 5.0 / 5.0 | 49.5 / 48.0 | 77.34 / 77.89 |
| Joint-8 | 0 / 0 | 40.5 / 35.0 | 77.34 / 77.89 |

The intermittent case separated the policies. The serving adaptive sampled
score reached zero in both seeds. Joint-8 bottomed at .216 and .256 and
never entered the 100 kbit/s tier. After the second intermittent episode,
its active restriction released in 37.0 s and 31.5 s, compared with 63.5 s
and 65.5 s for the serving adaptive policy. All three adaptive-derived
policies ended at reputation 1.0. Legacy ended at .70 and .76.

Joint-8 restricted the actor during 4.0 s of recurring false-report windows
versus 14.5 s for serving adaptive in both intermittent cases. It yielded
identical legitimate delivered bytes, identical faithful safety delivery,
and the same recovery-transfer delivery as serving adaptive. It denied
128,000 fewer flood bytes in seed 81 and 126,976 fewer in seed 82, equivalent
to 9.77 and 9.69 percentage points, respectively.
The Stage 5 reference showed the same denial loss. Both fail the
predeclared no-worse-denial gate. The legacy baseline denied the most flood
bytes and accumulated the most faithful-window restrictions. Its
100 kbit/s tier cost eight legitimate transfer packets in seed 81.

Both adaptive candidates and serving adaptive delivered 542 of 549
associated transfer packets in seed 81 and 542 of 547 in seed 82 in every
fixture. Of 600 planned packets, 51 and 53 fell outside association,
respectively. That opportunity loss is separate from radio or policy loss.
Faithful safety delivery in the intermittent cases stayed at 9,603/9,683
and 9,577/9,675 across modes. The small genuine service constraint in legacy
is a useful workload check. Candidate recovery timing alone still produced
no service gain over the serving adaptive mode.

Independent false-report labels differ from checker decisions. For example,
the serving adaptive checker rejected five of sixteen delivered mild
offset reports per seed and rejected five or six faithful reports, with
acceleration as the recorded reason. These are checker outcomes under a
controlled modeled trace, with no inference about real-world intent.
Online confidence stayed bounded by effective evidence and K at each
candidate publication. In one reference case it aged from .909 at 56 s to
.884 at 57 s during the association gap. It also remained high near some
false-report windows. This supports its use as an evidence-availability
quantity and supplies no probability calibration for report truth.

## M4 witness findings

| Assessment mode | Supported true cases (of 3) | Corroborated false cases (of 6) |
| --- | ---: | ---: |
| Unweighted | 3 | 3 |
| Reputation weighting, high or low | 3 | 3 |
| Current grouped method | 3 | 3 |
| Three-group exploratory quorum | 1 | 2 |
| Attested-installation exploratory gate | 2 | 1 |

A known shared lineage and a relayed copy each collapsed to one eligible
group and were insufficient. An unannotated, true pair and an unlinked
false pair used identical assessor inputs and received the same result.
Reducing uniform reputation and confidence lowered the weighted pair's
mass from 1.6245 to .144. It left the common direction and the existing
grouped evidence gates unchanged. Neither weight certified the observation.

The three-group quorum withheld both genuine two-witness examples and
accepted the coordinated three-witness examples. The installation gate
withheld the unannotated false pair and triple and the genuine
unannotated pair. It still accepted coordinated false testimony across
three attested distinct installations. Trusted provenance lets the current
system establish certain dependencies when recorded. Distinct identities
and installation attestations cannot demonstrate the absence of common
causes or collusion. The balanced conflict example remained inconclusive.
Neither offline safeguard passed the predeclared criteria.

## Computational results and reproducibility

The 16 reputation runs used 48.41 process CPU seconds. Median per-case CPU
was 2.98 s for legacy, 2.77 s for serving adaptive, 3.13 s for the Stage 5
reference, and 3.25 s for joint-8. The separate traced reference case peaked
at 1,170,416 bytes, with 32,690 retained after collection. Across 41,012
candidate publications, per-case p50/p95/p99 ranges were
44.0–48.7 / 82.2–88.9 / 110.4–135.1 µs for processing and
45.1–50.0 / 84.8–91.1 / 113.8–139.5 µs through the scoped in-process read.

The 54 pure M4 assessment cells used .64 CPU seconds over 3,456 calls.
Per-cell p99 maxima were 739.8 µs for grouped assessment, 390.3 µs with the
three-group gate, and 397.5 µs with the attestation gate. These short,
sequential timings describe the implementations under sampled host load
and are insufficient to infer a speedup. One traced attestation case
peaked at 8,024 bytes. No result packets were added by either study. The
prior live simulator fixture measured 1,273 modeled application bytes for
active M4 collection. That transfer and this in-process assessment are
separate from native cross-RSU publication. No authorized native Linux
testbed was available.

~~~powershell
python -B -m research.experiments.stage6_thresholds --output data/traffic_datasets/stage6-thresholds-reproduction/thresholds.json
python -B -m research.experiments.stage6_witnesses --output data/traffic_datasets/stage6-thresholds-reproduction/witnesses.json
python -B -m unittest tests.unit.test_stage6_thresholds_m4 tests.unit.test_stage6_recovery tests.unit.test_m4_corroboration -q
~~~

The [threshold record](stage6-results/thresholds.json) and
[witness record](stage6-results/witnesses.json) contain raw counts,
scenario definitions, timing and source fingerprints. Retain deterministic
enforcement and current M4 behavior. The reduction in faithful-window
restriction time is measurable but fails the safety-constrained selection
when paired with weaker attack denial. The next useful M4 input is
independently anchored evidence about common causes and coverage. The next
reputation comparison needs independently justified service and recurrence
profiles that maintain denial while reducing restrictive exposure.
No model was fitted and no held-out groups were opened.

Validation passed 507 Python tests, including ten native SUMO and 134
historical methodology tests, and 31 JavaScript tests. All four existing
replay fingerprints matched. The archive and source fingerprints, matched
traffic totals, and fixture disposition counts were checked. Linux/Mininet
validation, browser reruns, and Graphify regeneration were outside this
milestone. The host has no WSL distribution or configured native Linux
networking tools.
