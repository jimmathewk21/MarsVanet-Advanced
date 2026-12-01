# Stage 4D mathematical corroboration

`backend.security.m4.corroboration.assess_claim` evaluates a bounded Stage 4C
snapshot. It accepts a delivered Stage 4B claim, Stage 4C `EvidenceMatches`,
and an explicit simulation time. Optional behavioral trust and trusted lineage
are narrow immutable records. No input references the environment, engine,
scenario labels, ground truth or scheduler. The function does not publish
assessments, request observations, consume handoffs, or update reputation.
The [Stage 4E manager](M4_LIVE_HYBRID_VERIFICATION.md) reads failed gates and
decides whether more collection is useful.

The immutable `marsnet.corroboration_assessment.v1` carries `claim_key`
(including run and original episode), `evaluated_at`, method and
method version, the complete versioned settings, scope, evidence references,
groups, counts, method result and per-vote trust references, diagnostic
measures, individual gates, disposition and reason codes. The scoped evidence
and grouped coverage counts distinguish weak strength from missing coverage.
Unavailable numeric results are `null` when serialized. The pure interface
emits no record to the live dashboard or event history.

## Eligibility and provenance

The assessor retains Stage 4C's ambiguity and rechecks delivery receipts,
run, source, ages and spatial/temporal applicability. Positive readings must
have applicable measured extents. A checked-clear reading must cover the
claim's full area and observation interval. Both are mapped to `+1` if they
agree with the claimed predicate and `−1` if they disagree. Silence, a lost
packet, unknown, hearsay, ambiguous matches, and expired or invalid evidence
provide no vote. Lane observations cannot attribute an obstruction to a
subject by themselves. The original claimant and any trusted capture chain
explicitly derived from a claimant root are excluded.

Each root contributes at most one eligible record. Forwarded copies preserve
origin and receipt lineage. For equivalent copies, exclusion takes precedence
over inclusion and the selected receipt prefers the original first receipt
and the richer relay trace. Conflicting capture content under one root is
excluded. An assessment reports reasons and counts for the inputs it receives.
When the repository has already pruned or filtered records, those records are
outside its raw count. `distinct_roots` counts structurally valid supplied
roots before eligibility, and `eligible` counts the distinct roots that can
vote.

Group eligible roots by original source, across presence episodes. Optional
trusted `LineageLink` records can establish a shared capture chain or sensor
installation across sources. Connected provenance groups are transitive.
Conflicting annotations of the same kind for a root make the assessment
non-assessable. Missing annotations leave a dependency unknown. Shared relay
endpoints, overlapping footprints, and matching `sensor_id` profile strings
alone do not identify one shared installation or establish independence.

Within each group, pick the highest quality-times-freshness representative,
then the newest capture and finally the canonical root key. This order uses
no evidence sign. When positive-weight members disagree, preserve both roots
and the representative, mark the group disputed, and withhold its Method C
weight. Disagreement remains visible in the diagnostic and gate results.

## Three selectable methods

For an eligible observation, use the Stage 4C `quality` value as `V`.
The receiver checks a matched retained sensor record and source/episode.
The assessor checks finite values, scope, capability and receipts. The
synthetic harness currently derives quality from modeled visibility.
This value is not a measured sensor accuracy or a self-asserted network
grade. Visibility is counted once. Coverage limits applicability separately.

Freshness uses simulation time. With capture age `a = now − captured_at`,
experimental horizon `H = 12 s`, and lifetime `L = expires_at − captured_at`,
use `F = clamp(1 − a / min(H, L), 0, 1)`. The capture must also be unexpired.
Retention beyond the horizon can therefore yield an eligible zero-weight
reading. The freshness discount is applied once.

| Method | Computation |
| --- | --- |
| **A — `unweighted`** | Each eligible deduplicated root has weight 1. `S = ΣE / n`. |
| **B — `reputation_weighted`** | `W_i = R_i × C_i × V_i × F_i`. `S = Σ(W_i E_i) / ΣW_i`. The immutable trust snapshot must match run, source and episode, carry provenance and be sampled at or before evaluation within the configured 10 s window. If any eligible root lacks a usable snapshot or adaptive confidence, B returns an explicit unavailable result. Legacy confidence has no substitute in this method. |
| **C — `grouped_quality_weighted`** | Recommended initial experiment. Each undisputed group's representative contributes `W_g = V_g × F_g` and `E_g ∈ {−1,+1}`. `S = Σ(W_g E_g) / ΣW_g`. Each group contributes at most one unit. |

M3 reputation and confidence describe behavioral consistency. They can share
inputs, so multiplying them can amplify or suppress the same behavioral
signal twice. Method B retains them as an experimental comparison, with
per-vote timestamps and provenance. It does not establish reporting reliability.
Methods A and B retain per-root scores for comparison. Shared group gates
constrain any decision made using those two methods as well as Method C.

## Group diagnostics and decision gates

The [M4 dashboard](M4_DASHBOARD_AND_SCENARIOS.md#reading-the-panel) displays
these diagnostics for a selected retained assessment.

The grouped diagnostics are available with any selected method. Split the
nonnegative weights by sign to obtain `P = Σ W_g max(E_g, 0)` and
`N = Σ W_g max(−E_g, 0)`. Then `T = P + N`, `S = (P − N) / T`, and
`X = 2 min(P, N) / T`. Since `|P − N| ≤ T`, the score is in `[−1,1]`.
If `T = 0`, direction and conflict are unavailable. Positive and negative
group counts include positive-weight groups only. The assessment also records
disputed groups and full versus partial coverage among weighted representatives.

`N_eff = (ΣW_g)^2 / Σ(W_g^2)` measures weight concentration among usable
groups. It is unavailable at zero weight and cannot prove source
independence. The largest share is `max(W_g) / T`. Scale weights before
squaring to preserve the effective count for tiny weights. Compute the
leave-one-out directional range with prefix and suffix sums of positive and
negative mass. This preserves tiny remaining weights when a dominant group
is left out. The range is unavailable with fewer than two usable groups.
It is a sensitivity measurement, without a statistical coverage guarantee.

| Experimental gate | Default and rationale |
| --- | --- |
| Total grouped strength | At least `1.20`. Two groups at `.60` each reach this threshold. |
| Group count | At least `2` positive-weight groups. A single group can never pass admission to a disposition, even with custom gates. |
| Effective group count and largest share | At least `1.80` effective groups and at most `.67` largest share. Both limit concentration. |
| Coverage | At least `1` weighted representative covering the full observation scope. Report partial applicable coverage separately. |
| Direction | Selected and grouped scores must share a nonzero sign and each have absolute magnitude at least `.60`. |
| Conflict | At most `.35` inter-group conflict and no disputed group. |
| Stability | The leave-one-out range must remain at least `+.20` in a supporting direction or at most `−.20` in a contradicting direction. |

When enabled, the gates are always reported individually. A noncurrent or
expired claim, invalid input, or unavailable Method B input yields
`NON_ASSESSABLE`. For assessable inputs, conflict takes precedence over
insufficient weight, groups, concentration or coverage. Direction and
stability failures follow as `INCONCLUSIVE_UNSTABLE`. Only a passing set
yields `CORROBORATED` or `CONTRADICTED`. An empty denominator yields
insufficient evidence unless conflict already applies. The `on_failure`
classification is returned with each gate. For threshold-independent use,
set `CorroborationSettings(gates=None)` to get `DIAGNOSTIC_ONLY` when the
method's inputs are available. All thresholds and freshness parameters are
experimental. The dispositions concern the evidence and exact predicate,
without guarantees of truth or conclusions about intent.

## Synthetic worked examples

All observations below are illustrative. Freshness is one and coverage is
full unless stated. `+` supports a blocked-lane claim and `−` contradicts
it. B uses `R = C = 1` unless stated. The notation `—` means unavailable.

| Fixture | Explicit calculation for A, B and C | Default disposition |
| --- | --- | --- |
| 1. Two supporting captures | `.90+`, `.80+`. A is `2/2`. B with `R,C=(.80,.75),(.60,.50)` has weights `.54,.24`, hence `.78/.78`. C is `1.70/1.70`. | Corroborated. `N_eff = 1.70²/(.90²+.80²) ≈ 1.993`. |
| 2. Two checked-clear captures | `.90−`, `.80−`. A is `−2/2`. With the same trust values B is `−.78/.78`. C is `−1.70/1.70`. | Contradicted. Only affirmative applicable clearance is used. |
| 3. One strong capture | `1.00+`. Each score is `1/1`, but C has one group and no leave-one-out score. | Insufficient. |
| 4. Weak unanimity | `.20+`, `.20+`. A is `2/2`, B and C are `.40/.40`. | Insufficient because `T=.40`. |
| 5. Equal conflict | `.40+`, `.40−`. A is `0/2`, B and C are `0/.80`. `X=2×.40/.80=1`. | Conflict even though strength is insufficient too. |
| 6. Unequal conflict | `.90+`, `.30−`. A is `0/2`, B and C are `.60/1.20=.50`. `X=.50`, leave-one-out `[-1,1]`. | Conflict. |
| 7. Multiple relays | One `.90+` root delivered directly and by two relays. A is `1/1`, B and C are `.90/.90`. | Insufficient. There is one root and two duplicate delivery rows. |
| 8. Repeated source | `.60+` and `.90+` across two episodes of one source. A is `2/2`, B is `1.50/1.50`, C is `.90/.90` with one representative. | Insufficient. A contrary positive-weight member would mark the group disputed. |
| 9. Known shared lineage | Three `.90+` roots share linked provenance. An independent `.80−` remains. A is `2/4=.50`, B is `1.90/3.50≈.543`, C is `.10/1.70≈.059`. `X≈.941`. | Conflict for all methods because the grouped guardrail applies. |
| 10. Apparently independent malicious witnesses | Two `.90+` false reports have separate, plausible provenance. A is `2/2`. B and C are `1.80/1.80`. | Corroborated. This exposes a failure case when available witnesses are all wrong or dependencies stay hidden. |
| 11. Legacy confidence missing | Two `.90+` captures. A is `2/2`, B is `—`, C is `1.80/1.80`. | A and C corroborate. B is non-assessable. |
| 12. Expired or ambiguous evidence | The expired and ambiguous captures contribute zero usable roots. A, B and C are `—`. | Insufficient for a current claim. An expired claim is non-assessable. |
| 13. High-reputation false claimant | The claimant's own `.90+` is excluded. Two `.90−` independent clearances give A `−2/2` and B and C `−1.80/1.80`. | Contradicted on the predicate only. |
| 14. Accusation without attribution | Lane observations supply no subject-specific evidence. A, B and C are `—`. | Insufficient. No accusation triggers a penalty. |
| 15. One-group removal reverses direction | `.90+`, `.75−`, `.70+`. A is `1/3`, B and C are `.85/2.35≈.362`. Removing `.90+` gives `−.05/1.45≈−.034`, removing the negative gives `1`. | Conflict under the defaults. Under the relaxed conflict gate below it is unstable. |

The threshold sensitivity tests use the same evidence and change only the
gates. Lowering minimum strength from `1.20` to `.80` changes two `.45+`
groups from insufficient to corroborated. Tightening maximum conflict from
`.35` to `.20` changes `.90+,.80+,.20−` from corroborated to conflict
(`X=.40/1.90≈.211`). Raising maximum conflict to `.70`, lowering minimum
direction to `.30`, and requiring only non-reversal for stability changes
case 15 from conflict to unstable, since leave-one-out crosses zero.

## Limits and reproduction

The interface caps supplied observations at 128, behavioral trust snapshots
at 128, and lineage annotations at 256. Grouping uses indexed labels and a
union-find, with no pairwise similarity scan. For `n` observations and `l`
links, it uses `O(n+l)` space, sorting takes `O(n log n + l log l)`, and the
indexed joins are near-linear. Aggregation and leave-one-out take `O(n)`.
The assessed fleet, provenance, and sensor quality are simulated. Repeated
sources, shared roots and validated common upstream inputs are constrained.
Undetected coordination, apparently independent false reports, fabricated
sensor readings, or a disagreement injected into a dependent group can
still produce a false or inconclusive assessment. The model has no real-world
credential verification or collusion classifier.

Run `python -m unittest tests.unit.test_m4_corroboration -v` for the synthetic
examples, input bounds, provenance and hidden-label tests. A future caller
can pass `sim.passive_evidence(claim.key)` from one simulation-time snapshot
into `assess_claim(claim, matches, now)`. The collector and clock stay under
the caller's control. Run `python -m scripts.check_replay` for the four
compatibility fingerprints. The complete regressions use the Python,
historical, JavaScript and optional native SUMO commands in the README.

## Validation and performance

Validation passed 324 application Python tests, including eight native SUMO
cases, plus 134 historical Python tests and 27 JavaScript tests. There were
zero failures or skips. An isolated SUMO 1.27.1 fixture also delivered two
distinct passive observations through the modeled network and returned
`CORROBORATED` with experimental direction `+1`.

All four replay hashes match `3846aa7`. Separate 600-tick paired runs in
legacy and adaptive mode compared the committed engine with the working
tree. Both sides enabled Stage 2, Stage 3 and Stage 4B/4C and offered matching
claims and observations. One side ran 12 pure assessments per mode. Status,
reports, forwarding, mitigation, reputation, confidence, packet outcomes,
M2 evidence, doubt, scheduling, Stage 4B/4C records and existing RNG states
matched. This checks that an explicit assessment has no runtime effects.

The isolated Windows fixture used eight records forming seven groups and 128
records forming ten groups from the modeled source set. The two samples had
two and 24 trusted lineage annotations, respectively. The method rows
measure each selected score step after eligibility and dependency grouping.
Method C's numerical aggregation is included in the group diagnostics row.
The total rows include validation, grouping, diagnostics, gates and output
construction. Each kernel had 200 timed calls and each total had 180.

| Operation | Eight records p50 / p95 (µs) | 128 records p50 / p95 (µs) |
| --- | ---: | ---: |
| Evidence validation, eligibility and deduplication | 203.85 / 321.7 | 3,756.0 / 4,778.3 |
| Provenance grouping | 120.8 / 219.6 | 1,904.95 / 2,234.8 |
| Group diagnostics, including C aggregation and leave-one-out | 21.35 / 40.0 | 41.4 / 46.2 |
| Method A score and vote records | 14.9 / 16.5 | 277.75 / 582.7 |
| Method B score and vote records | 24.1 / 26.9 | 309.5 / 332.5 |
| Method C vote records from diagnostics | 20.5 / 21.1 | 23.3 / 31.0 |
| Gate evaluation | 10.0 / 11.8 | 14.95 / 23.7 |
| Total A | 638.3 / 838.4 | 6,797.7 / 10,244.5 |
| Total B | 728.2 / 1,013.5 | 7,000.55 / 10,483.3 |
| Total C | 704.55 / 1,039.7 | 6,425.7 / 9,842.5 |

With 128 inputs, incremental `tracemalloc` retained/peak bytes were
28,856/60,816 for A, 31,928/63,216 for B, and 19,368/58,480 for C. With
eight inputs, the retained range was 4,736–5,056 bytes and peaks were
12,560–12,584 bytes. These figures exclude caller-owned input snapshots and
represent the cost of one assessment and its output in the fixture.

To repeat, use the unit fixture builders with 8 or 128 inputs spread over
sources V02–V12, assess at T+0.1, and assign one trusted chain to V04 and V05
captures. Set quality to `.55 + .06 × (index mod 7)` and use checked-clear
for source offsets divisible by five. Sample the `filter_evidence`,
`group_evidence`, `group_diagnostics`, `score_method`, `evaluate_gates`,
and `assess_claim` calls with a monotonic clock. Start tracing after
building the input snapshots and retain a single assessment during the
memory read. Keep assessment work outside packet forwarding when integrating
it in Stage 4E. The fixture supports no large-fleet performance inference.
