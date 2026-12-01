# Stage 4E live hybrid verification

## Enable the pipeline

Live M4 is disabled in the normal server and default simulator. An in-process
research caller can construct a `SimEngine` with explicit `DoubtSettings`,
`VerificationSettings`, `ApplicationSettings`, `CollectionSettings` and
`LiveVerificationSettings`. The existing Stage 2 collection, preprocessing,
and structured evidence settings remain independent. Audit eligibility still
requires both Stage 3 evidence families. If pending Stage 3 settings remove
the scheduler on reset, the live pipeline stays off in that run.

```python
from backend.core.engine import SimEngine
from backend.security.doubt.models import DoubtSettings
from backend.security.m4.collection import CollectionSettings
from backend.security.m4.ingress import ApplicationSettings
from backend.security.m4.sessions import LiveVerificationSettings
from backend.security.verification.models import VerificationSettings

sim = SimEngine(doubt_settings=DoubtSettings(),
                verification_settings=VerificationSettings(),
                application_settings=ApplicationSettings(),
                collection_settings=CollectionSettings(),
                live_verification_settings=LiveVerificationSettings())
```

Add explicit, compatible Stage 4B issuer policies and Stage 3 claim authorities
to exercise critical claims. A sender's emergency request alone leaves the
scheduler untouched. A successful explicit Stage 4B grant supplies the typed
handoff to the existing Stage 3 admission path. Stage 3 can still reject it
under its configured authority or capacity rules. Live M4 records the admission
result. The manager also rechecks applicable Stage 4B authorization when it
receives a critical handoff, including matching scope and observation time
and a candidate deadline within the grant. The reserved conflict route remains inactive.

## Scheduler handoffs and claim resolution

`backend.security.m4.manager` is the only automatic consumer in the opted-in
engine. The Stage 3 scheduler retains priority, budget intervals, eligibility,
expiry, deduplication and its independent audit RNG. Its pull accepts a
consumer capacity bound. With all slots in use, eligible work remains in the
Stage 3 queue and can expire there. A consumed handoff rejected for local
scope, identity or claimant occupancy is recorded as an explicit disposition.
There is no second queue. A trusted caller using the separate manual Stage 3
pull draws from the same queue and budgets as the automatic consumer.

A claim-linked handoff resolves its exact run, vehicle, episode and claim ID.
An advisory or audit selects the most recently observed eligible factual claim
for that origin and episode, breaking equal times by ascending claim ID. An
assertion about a named subject is outside this live lane-obstruction scope.
An emergency assertion can qualify through a behavioral route without being
granted critical priority. Deprecated and expired claims are absent from
the live registry. The manager records `NO_ELIGIBLE_CLAIM` for an empty
selection. A started claim key can start only once in the run, including after
an inconclusive or expired outcome. A correction has a new identity and needs
its own Stage 3 handoff. There is no automatic reconsideration.

## Session execution

A `marsnet.verification_session.v1` can move through `CREATED`,
`PASSIVE_EVALUATION`, `ACTIVE_COLLECTION`, `AWAITING_RESPONSES`, and
`REASSESSMENT`. It ends at `COMPLETED`, `EXPIRED` or `CANCELLED`. The session
retains the exact claim key, route, priority lane, candidate, deadline,
method/configuration version, evidence roots and bounded query history.

After normal movement, safety forwarding, mitigation and Stage 3 observation,
the adapter captures bounded work under the engine lock. Stage 4D mathematics
runs with the lock released. Commit revalidates the manager generation,
simulation tick and time, pause/reconnect epoch, repository revision, current
claim digest and episode, session state, deadline and Method B trust inputs.
Changed inputs cause a stale calculation to be discarded and scheduled again
when the session is still applicable. The simulator uses its existing worker
and no additional background threads. At accelerated speeds this service runs
once after the ordinary substeps in a driver call.

Every session assesses passive evidence first. A corroborated or contradicted
assessment finishes without queries. Insufficient, conflicting or unstable
evidence can prompt a query to an associated witness with historic applicable
coverage and an unrepresented source. The caller can optionally supply a
trusted Stage 4D lineage annotation for an already delivered root. Annotations
are bounded to two distinct kinds per root and retire with the evidence.
Unannotated dependencies remain unknown.

At most one query is outstanding per session. It requests the neutral
predicate and observation scope. The simulated recipient responds from
retained captures after at least `.1` simulated seconds, using the Stage 4C
query/reply contract and successful modeled delivery. A valid reply,
expiration, departure, or change to applicable passive evidence triggers
reassessment when the session is still current. A lost actual offer is not
retried. A pre-offer budget deferral can be reconsidered on a later tick
within the deadline. Missing witnesses, occlusion, packet loss and unknown
replies contribute no opposing evidence. The only truth access is in the
separate synthetic sensor fixture. The live manager receives claims,
observations, narrow endpoint summaries, and scheduling metadata.

## Mathematical defaults

Stage 4D Method C is the default. An experiment can explicitly choose A or B.
Method B retains an unavailable assessment when legacy M3 supplies no adaptive
confidence. The live outcome wraps that assessment as inconclusive and keeps
its reason. The default gates and 12-second freshness horizon are unchanged.
The gates remain provisional and are documented in the
[Stage 4D methodology](M4_MATHEMATICAL_CORROBORATION.md).

For binary signed evidence with identical usable weights, `S=(P−N)/(P+N)`
and `X=2 min(P,N)/(P+N)`, so `X = 1 − abs(S)`. With the defaults, `X ≤ .35`
already implies `abs(S) ≥ .65` for the grouped score. The `.60` grouped
direction magnitude gate is redundant in that case. The selected comparison
method, direction agreement, within-group conflict, coverage, concentration,
and leave-one-out stability still have distinct roles. Neither corroboration
nor contradiction gives a guarantee about truth or malicious intent.

## Resource bounds and deadlines

| Limit | Experimental default and rationale |
| --- | --- |
| Live sessions | Six, one per claimant and one per exact neutral `EvidenceScope` (predicate, lane, rectangle and interval). Nearby geometry does not imply equivalence. |
| Query offers | Four per session and twelve in a rolling five simulated seconds. One outstanding per session, also subject to Stage 4C's 16 outstanding and 128 query identities per run. |
| Bytes | 58,368 offered and 49,152 accepted reply bytes per rolling five seconds. The ceilings use twelve maximum 768-byte queries and 4,096-byte replies. Stage 4C medians of 354 and 839 bytes describe typical fixtures, not capacities. |
| Packet work | Shares the Stage 4C eight-offer tick cap. Byte reservations use actual encoded wire length before a live offer. Lost packets count toward offered bytes. Successful validated replies count toward accepted bytes. |
| Assessment work | Two bounded snapshots per serviced tick. Each uses Stage 4D's existing 128-observation cap. |
| Retention | 32 recent terminal outcomes and 32 recent handoff dispositions. Run-local started-claim ledger is capped at 512, matching the Stage 4B claim identity ledger. Up to 256 unexpired handoff IDs are tracked. |
| Clock | Session duration up to 5 s, query timeout up to 1 s, `.2` s minimum active window and `.1` s modeled response delay. |

The session deadline is the earliest of claim expiry, candidate expiry and
start plus the configured duration. Stage 3 candidate expiry retains its
existing meaning. With less than `.2` simulated seconds available, the
manager records `ACTIVE_WINDOW_TOO_SHORT` and finishes with the available
inconclusive disposition. A faster simulation driver can still step over an
otherwise usable reply window. At the deadline, expired claims take precedence.
An ended claimant episode or missing/superseded claim is cancelled. If only
the candidate or session limit elapsed, the otherwise valid claim is
inconclusive. The most recent assessment is retained as dated evidence in
that outcome. No passing assessment commits at or beyond a deadline.

Stage 4C preserves historically applicable observations across handover and
witness departure. Query replies must use their original run and episode.
Closing a session cancels its outstanding Stage 4C queries. Pause or SUMO
disconnect freezes the live state and rolling budgets. Same-provider
reconnect revalidates observations and episodes and resumes after the user
resumes simulation. Reset or provider change clears live state and its
retained outcomes, queries and budgets.

## Transport and observability

Live collection reuses the non-safety `APP_DATA` UDP 9010 carrier. I2V queries
and V2I replies use normal routing, M1, applicable M3 meters, RSU capacity and
the Stage 4C radio RNG. The M2 enforcement scope is unchanged. Existing safety
work executes first, and there is no verification wait gate for forwarding.
The network model processes each offered packet at one simulation instant.
It has no queued end-to-end safety delay measurement. Wall-clock tick cost
is reported separately.

Enabled offers contribute to Stage 2 measured traffic when configured. This
can feed behavioral doubt and create additional advisory demand. The shared
Stage 3 budgets, one-time claim rule, and live query/byte/tick/deadline caps
bound that loop. Independent seeds preserve old loss draws. Shared capacity
can still change which packets arrive.

`live_verification_snapshot()` is an internal immutable read. It returns
current occupancy and query/byte window usage separately from cumulative
counters, the recent handoff dispositions, and bounded recent outcomes.
`marsnet.verification_outcome.v1` retains the terminal session, timestamps,
passive and active roots, per-query offers, delivery and timeout, plus the
optional Stage 4D `Assessment` with grouping, direction, strength, conflict,
effective groups, stability, coverage, gates and reasons. Unexamined claims
have no factual outcome. M4 outcomes do not change reputation or mitigation.
Stage 4F exposes these snapshots through the [M4 dashboard](M4_DASHBOARD_AND_SCENARIOS.md)
and documents a repeated capacity test with dashboard polling. Broader research
calibration and evaluation remain later work.

## Deterministic demonstrations

Use `python -m unittest tests.unit.test_m4_live_verification -v`. The fixtures
exercise passive critical corroboration, active corroboration at the next
tick, checked-clear contradiction, deterministic low-doubt audit routing,
elevated-doubt claim selection and an empty advisory. They also cover
conflict, loss and occlusion, shared capture lineage, false corroboration
with apparently independent witnesses, capacity and byte limits, deadlines,
supersession, departure, reset and stale unlocked calculations. Native SUMO
fixtures exercise disconnect, reconnect, completion and provider cleanup.
These are synthetic observations and experimental dispositions. Apparently
independent collusion and unrecognized shared provenance can still fool
the system.

## Validation and measurements

The complete validation used `RUN_NATIVE_SUMO=1 python -m unittest discover
-s tests -q` with the environment variable set in the shell, both historical
Python suites from the README, and `node --test tests/frontend/test_dashboard_ui.js`.
There were 345 application Python tests, including nine native SUMO tests,
134 historical Python tests and 27 JavaScript tests, with zero failures or
skips. The live native fixture on SUMO 1.27.1 kept an outstanding investigation
across disconnect and reconnect, then completed and cleared it on a provider
change. A hidden-label test changes the event label without changing any
delivered evidence and gets the same live outcome.

All four default replay hashes match `16588af`. In separate 600-tick paired
legacy and adaptive runs, Stage 2, Stage 3 and Stage 4B/4C were enabled while
live M4 stayed disabled. Identical explicit offers and handoffs preserved
forwarding, mitigation, reputation, confidence, packet outcomes, traffic
evidence, doubt, scheduler behavior, claims, Stage 4C history and existing RNG
states.

### CPU and locking

The 12-vehicle Windows timing used seed 14. Idle compares four 60-tick runs
with and without an opted-in consumer and no live handoffs. Steady passive
and active timings use 24 fresh fixtures each. The lock probes measure
outermost hold intervals. The prepare and commit rows isolate the locked M4
work from ordinary forwarding.

| Operation | p50 / p95 (µs) |
| --- | ---: |
| Idle driver tick, live off | 849.7 / 2,197.7 |
| Idle driver tick, live on | 832.1 / 2,106.6 |
| Claim resolution alone | 5.2 / 7.1 |
| Handoff validation and session creation, including resolution | 35.9 / 50.2 |
| Locked passive lookup | 20.4 / 25.8 |
| Unlocked assessment with one applicable record | 115.2 / 125.8 |
| Unlocked assessment with two applicable records, including reassessments | 150.7 / 181.7 |
| Active query orchestration | 198.75 / 215.8 |
| Terminal outcome publication | 13.75 / 18.8 |
| Locked preparation / locked commit | 99.85 / 407.9 and 30.9 / 223.2 |
| Passive / active driver tick | 1,189.0 / 1,317.5 and 1,338.05 / 1,466.8 |
| Longest outer hold in each passive / active fixture | 997.65 / 1,097.0 and 1,145.1 / 1,251.7 |

Five saturated fixtures delivered 128 applicable records through Stage 4C.
Median ticks were 1.05 ms without an assessment and 4.87 ms with one. The
mathematics took a median 3.24 ms outside the lock. The longest lock hold
within the median assessment tick was 1.53 ms when measured across the five
per-tick hold measurements. A separate controlled CPU-time envelope padded
the actual math to 10 ms to model the heavier Stage 4D workload. Four such
ticks took 11.93–12.00 ms, with the entire math envelope outside the lock.
This still consumes the simulator driver's wall time, even when other
threads can acquire the engine lock. The measurements do not imply that two
jobs have the same driver cost as one.

### Capacity, expiry and memory

In the saturation fixture, eight critical claims with distinct exact scopes
arrived just before the five-second Stage 3 budget boundary. One deliberately
tiny byte budget kept sessions open. Four sessions started before the
boundary. Two more started at the boundary, leaving two claims in the Stage 3
queue. The measured fragment recorded three slot deferrals and 30 per-tick
byte deferrals. No additional sessions or network offers were created in
those deferred slots. In the separate successful fixtures, passive
verification finished on the handoff tick with no network offers. Active
verification finished one `.1` s tick after handoff with one 363-byte query
and one 845-byte reply.

The candidate-lifetime sweep used `.15`, `.25`, and `.35` s. At handoff the
remaining windows were `.05`, `.15`, and `.25` s. The first two completed
inconclusively with `ACTIVE_WINDOW_TOO_SHORT` and zero offers. The third
completed with one query. Separate deterministic tests force reply-byte
deferral and show claim expiry versus an otherwise valid incomplete outcome
at candidate expiry. This workload supports active collection without
changing Stage 3 expiry, while short windows can exclude it.

The idle manager traced 3,312 retained bytes and 5,464 peak bytes in its
fixture. Tracing an existing engine from before one active handoff measured
18,408 retained and 30,829 peak bytes after query send, and 25,762 retained
and 43,501 peak bytes after completion. These incremental figures include
related ordinary tick allocations. The six internal session records and
referenced state occupied about 23,359 reachable bytes, counting shared
objects once. A 35-session run retained 32 outcomes and 32 handoff records
after eviction, reaching about 197,429 bytes for those histories in the
two-observation fixture. Heavier retained assessments may occupy more.

### Network and feedback

The paired burst cells warmed up Stage 2 and adaptive M3, then added six
synthetic background observations per tick for 14 ticks. Background offers
were inserted before or after ordinary forwarding in the test harness.
Live query/reply orchestration always ran after ordinary forwarding. The
enabled cell added one 408-byte query and 823-byte reply. `APP_DATA` below
includes the background observations. Safety delay is not a modeled queue
metric. All delivered packets in the fixture completed at their offer time.

| RSU capacity and background order | APP_DATA delivered, off → on | Safety delivered, off → on | Telemetry delivered, off → on |
| --- | --- | --- | --- |
| 2 Mbps, either order | 83/83 → 85/85 | 63/63 → 63/63 | 24/24 → 24/24 |
| .25 Mbps, before safety | 72/83 → 72/85 | 53/63 → 52/63 | 14/24 → 13/24 |
| .25 Mbps, after safety | 61/83 → 61/85 | 63/63 → 63/63 | 24/24 → 24/24 |

The burst offered 52,812 bytes with live verification off and 54,043 with it
on. The constrained before-safety cell delivered 45,814 and 45,770 bytes of
`APP_DATA`, respectively. One fewer safety packet arrived in the enabled
cell. Shared capacity carries effects across adjacent ticks despite the
same-tick safety-first order.

A separate early paired Stage 2 read measured V02's short outgoing window
right after the live reply. It increased from five packets and 1,300 bytes
to six packets and 2,123 bytes. The sampled witness had unavailable M2
doubt, M3 doubt zero, overall doubt zero, and the same mitigation state in
both cells. A second matched probe waited until V02 had usable M2 evidence
at T+20. At T+20.2, its short window grew from six packets and 1,720 bytes
to seven packets and 2,557 bytes. Usable M2 doubt and total doubt remained
zero through T+21.4, and both runs kept M2 `NORMAL` and M3 `OBSERVED`.
These samples show the offered-traffic feedback path without establishing
its magnitude on other baselines. The resource caps and one-time claim
rule contain the possible loop without changing Stage 2 or Stage 3 mathematics.

To reproduce, use `make_live`, `capture_from` and `deliver_claim` from the
unit fixture. Time the manager's resolution, handoff, preparation, query,
commit and terminal methods and the assessor using a monotonic timer. For
the saturated lookup, retain and publish 128 time-zero captures from at
least eight associated witnesses, offering eight per tick. For the capacity
check, issue eight scoped claims just before a five-second boundary with
separate allowed issuers. For the burst, use a 30.4 s warm-up and insert the
background offers before V01's ordinary tick or after V12's. Compare paired
offered and received counts with and without live scheduling. These samples
cover the existing simulator fleet and are not larger-fleet or field results.
