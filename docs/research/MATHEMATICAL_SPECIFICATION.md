# Stage 5 mathematical specification

The [mandate](../../MARSNET_STAGE5_AUTONOMOUS.md) governs candidate equations.
Existing physical checks and adaptive recovery gates are specified in
[adaptive trust](../methodologies/ADAPTIVE_TRUST.md). Scores and weights are
dimensionless. All runtime elapsed times use simulated seconds. Exposure uses
weighted associated vehicle-hours. Candidate experimental definitions,
settings and availability rules are recorded alongside implementation.

## Runtime evidence and update order

Only delivered, identity-bound M3 observations feed routine trust. A strictly
increasing report timestamp must belong to the current presence and fall
within five simulated seconds by default. A first valid report establishes
an anchor. Comparable passes and temporal violations require a current
anchor. Absolute speed violations can supply evidence independently. Missing
checks supply no credit. Repeated, reordered, future and prior-episode reports
do not unlock confidence. A changed physical-check definition clears the
candidate's moments and streak while preserving the accumulated score.

The routine channel estimates behavior. Targeted and eligible-population
audit outcomes retain independent counts, scheduler route and latest completion
time. Conditional audit sampling cannot estimate the fleet distribution by
itself. M4 factual outcomes never directly score personal trust.

For a routine observation, decay long/short moments, add qualified inputs,
derive coverage and stability, choose prospective parameters, age and update
confidence, and apply the adaptive reputation gates. Publish the immutable
candidate immediately. Periodic regional calculations and optional model
forecasts publish independently. The model worker never blocks the simulation
tick. API reads and candidate calculations issue no simulated packets.

## Provisional individual evidence features

| Feature | Definition |
| --- | --- |
| Observation quality | 1 for the eligible checks above. Unavailable checks give no credit. |
| Aggregate coverage | Decayed eligible count divided by decayed delivered checks examined. This measures applicability among delivered reports. |
| VBR | Decayed valid fraction of eligible checks. |
| HVS | Mean checker severity among eligible violations. Zero with adequate support and no violations. |
| Normalized VRR | Fraction of eligible adjacent check pairs with two violations. Missing checks or gaps beyond the short timescale break adjacency. |
| Long and short stability | Separately decayed `VBR*(1-VRR)` with 30 s and 5 s default half-lives. |

The support gates default to three effective eligible observations, two
effective pairs, and 0.60 coverage. The combined score is
`2*(0.45*(1-VBR)+0.35*HVS+0.20*VRR)-1`. With adequate pair support
and VRR at least 0.25, raise its lower bound to zero. The weights are
configurable and uncalibrated. Observation quality credits new confidence.
Aggregate coverage gates influence. Applying coverage again as observation
weight is an offline comparator.

## Regional risk and Alpha

An allowlisted in-process adjudicator supplies a regional incident key, time,
severity and at least two distinct source, capture-root and dependence-group
references. The explicit M4 adapter can reuse a retained corroborated
assessment with full-coverage supporting groups in a single modeled region.
The adjudicator supplies the stable incident key and severity. Repeated keys
or roots are suppressed. The default admission delay is two seconds.
Hidden common causes and mistaken assessments remain possible.

The numerator sums severity weighted by elapsed time. The denominator sums
associated vehicles per tick with the same exponential decay, converted to
vehicle-hours. The default weighting half-life is 120 s. Rate is
`1000*numerator/exposure`. Below 0.005 weighted hours it is unavailable.
Adequate measured exposure and zero admitted incidents gives zero rate and
still abstains from regional influence for lack of independent support.
Regional publication defaults to every five seconds.

A validated Alpha RF can supply `alpha_r` from supported regional rate and
exposure. The individual must be in a stable current region and have both
fresh, eligible Stage 3 families. The provisional regional entry dwell is
two seconds. Otherwise `alpha_r` falls back to .12. With supported routine
behavior and the previous aged confidence `C_B`, apply
`clip(alpha_r*(1+eta*C_B*B),.01,.33)`, with eta .25 by default. This
confidence measures evidence support, including valid evidence of violations.

## Beta, K, confidence and R0

Regional Beta requires approved definitions for `A_r`, `O`, `P`, `E` and
their compatible units. `ROR=min(O,P,E)` is defined by the mandate, with its
inputs still open. The regional multiplier stays unavailable. Use .02
without support, or the provisional individual `.02*(1+gamma*VBR)` with
configurable default gamma .5. A supported portable RF may add a cached
residual bounded to ±.01 by default. Final Beta stays within .02–.25.

K uses the existing integer 1–1000 contract and fallback 5. With supported
coverage and long stability, the provisional candidate is
`round(Kmin+(Kmax-Kmin)*(1-IBS_long))` using nearest-even rounding and
default range 3–10. This leaves the original undefined `S` open. The
offline grid selects K bounds on separately labeled calibration data.
Adopt evaluated bounds explicitly through the Python settings contract.

Short stability determines `H=Hmin+(Hmax-Hmin)*IBS_short` with default
range 5–25 s and fallback `Hmin`. Decay effective count and old confidence
by `2^(-elapsed/H_previous)`. Add newly eligible weight, spaced at least
0.5 s by default. Set `C*=n_eff/(n_eff+K)` and
`C_new=min(C*,C_aged+delta*w_new)` with default delta .10. A missing or
duplicate observation contributes zero weight.

For an eligible violation the candidate uses `R'=max(0,R-alpha*severity)`.
A qualifying valid streak receives `R'=min(1,R+beta)`. The existing
adaptive gates require K distinct consecutive valid checks, at least 2 s
by default, and enough elapsed time at the default .025 reputation points
per second recovery cap. A violation or candidate-ineligible observation
clears the streak. Handover preserves score and selects subsequent regional
parameters prospectively.

The indexed, run-local modeled source/address history gives unfamiliar
identities the catalog's .50–.95 prior, or .75 fallback, and zero confidence.
Exact modeled identity and address can restore the previous score, aged
confidence and count with plausible position, speed and direction under the
existing motion limits and a five-second continuity gate. The history
retention horizon is 120 s by default. At most four recent alternatives can
flag ambiguous continuity. Similarity alone transfers no reputation.
Source/address binding supplies no cryptographic authentication.

## Resource limits

Up to 128 active and 128 departed identities, 32 regional cells, 128 incident
ledger entries with up to eight roots each, and fixed-size evidence moments.
The incident key and root ledger retains entries for twice the configured
regional half-life. Model work has one process-wide worker and at most
two queued or active batches. With no fitted artifacts the runtime performs
zero RF inference. Fresh runs clear private history.

The [Stage 6 exploratory validation](STAGE6_PROTOCOL.md) reuses these
definitions. Its isolated candidate engine reads the existing candidate
confirmation and reputation gates for the simulator-only comparison.
The serving application retains its existing enforcement.

## Stage 6 regional Beta candidate input contract

The isolated prototype reuses the Stage 5 regional incident authority,
root/group independence, deduplication, delay, exposure, and decay.
Its stream is limited to separately adjudicated attacks. An obstacle
claim, a score, a denial decision, or an unclassified incident supplies
no attack classification. Attack admissions are monotonic per region,
and the inherited admissible observation age is one regional half-life.
Coverage is supplied separately as the aggregate of observed vehicle
exposure in a scoped association cohort. A claim of coverage reflects
the ability to adjudicate both detected and absent attacks.

| Input | Unit and normalization | Support or missingness |
| --- | --- | --- |
| Independently supported attack rate | Exponentially weighted attack count divided by compatible weighted associated vehicle-hours, multiplied by 1,000. Optional provisional normalization is rate / (rate + 1,000). | Use the inherited 0.005 weighted vehicle-hour floor and fresh coverage at least 0.60. Supported coverage with no admitted attacks gives measured zero. |
| Regional attack severity | Weighted mean on the existing 0–1 severity scale. The numerator reuses the severity sum used by Alpha. | At least one effective weighted attack under eligible coverage. Conditional mean is unavailable with no attacks. |
| Regional attack recurrence | 0–1 share of weighted attacks following a prior distinct attack in the same region within one half-life. Simultaneous events do not count as temporal recurrence. | At least two effective weighted attacks under eligible coverage. This measures regional temporal recurrence rather than repeat-offender identity. |
| Observation coverage | Weighted observed vehicle-hours divided by weighted associated vehicle-hours on the same interval. | Fresh independent coverage expires after one publication interval by default. Below the exposure floor the ratio is unavailable. |
| Regional behavioral stability | Vehicle-hour-weighted mean of eligible routine individual stability in the covered cohort, normalized by comparable hours. | At least 0.005 comparable weighted hours under eligible coverage. Ineligible and missing cohorts contribute no stability credit. |

The default exponential half-life is 120 simulated seconds. Compatible
interval counts and exposure use end-of-interval weight as in Stage 5.
Publication defaults to five simulated seconds. A rate remains conditional
on the modeled coverage and adjudication scope. The evidence gates and the
normalization scale are provisional. The prototype publishes only regional
aggregates, scoped by region, revision and simulation time.

Coverage placement was compared under a fixed synthetic adjustment. The
gate uses the full supplied adjustment after qualification. The weighting
alternative scales that adjustment by coverage above the same threshold.
Both abstain below that threshold or on stale evidence. Assign no mapping
from these experimental inputs to the earlier `A_r`, `O`, `P`, `E`
symbols. The serving runtime continues to use its deterministic Beta
fallback and does not import the prototype.
