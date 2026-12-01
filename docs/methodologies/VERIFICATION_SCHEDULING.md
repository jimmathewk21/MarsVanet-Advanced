# Stage 3C verification eligibility and scheduling

Stage 3C prepares investigation candidates from authorized claim metadata and
current [Stage 3B results](BEHAVIORAL_DOUBT.md). A dispatch hands a candidate
to an in-process consumer. The candidate contract represents a request or
advisory and carries evidence provenance for a future M4 decision. Forwarding,
mitigation, and trust continue to consume their existing inputs.

## Eligibility and order

| Priority | Route | Eligibility and candidate |
| --- | --- | --- |
| 1 | Critical claim | A trusted in-process adapter submits a typed `ClaimObservation` with explicit critical importance and an authority in the configured allowlist. The claim must match the current run and active presence episode, be current in simulation time, and apply to the vehicle's current scope. Doubt can be low or unavailable. Produces a claim-linked request. |
| 2 | Elevated doubt | At least two distinct usable observations from one evidence family reach .70 by default. M2 compares non-overlapping medium windows. M3 uses distinct, fresh report timestamps and existing checker severity. A missing or subthreshold family clears its streak, and a gap beyond the preceding observation's lifetime restarts it. Produces a vehicle-level advisory. |
| 3 | Low-doubt audit | Both families are usable and known doubt is at most .20. One 5% draw occurs at the first eligible Stage 3B publication in each 15-second simulation interval for that active episode, provided an audit is not already pending. Produces a vehicle-level advisory. |

Repeated evaluations of the same observation cannot establish persistence.
Parallel evidence families do not accumulate a shared streak. When both
families qualify, the stronger newest qualifying observation is the recorded
basis. The Stage 3B maximum is preserved separately. Ordinary safety
telemetry supplies its existing physical observations. Critical importance
comes from the explicit claim adapter. Synthetic authorizations in the tests
and example represent only that contract.

An audit opportunity is identified by run, active presence episode, and
simulation-time interval. Vehicles are visited in sorted ID order. The
scheduler uses its own seeded `Random` instance and resets it at a fresh run.
The selected count records successful draws. Queue limits and dispatch budgets
can still block a selected candidate. Snapshot reads and consumer pulls use
the current evidence and consume no audit draws.

`IndependentConflictEvidence` reserves a typed claim and external evidence-ID
boundary. Independent source assessment and conflict detection belong to M4.

## Defaults and rationale

| Setting | Default and rationale |
| --- | --- |
| Activation | Disabled. Supply both `DoubtSettings` and `VerificationSettings` explicitly. The Stage 3B dependency provides current evidence and presence identity. |
| Claim authorities | Empty tuple. Trusted adapters must be configured explicitly. The caller supplies the authority separately from the claim. |
| Elevated threshold and persistence | .70 and two observations. These are experimental controls to require repeat support from the same family before queuing an advisory. |
| Low threshold and probability | .20 and 5% per opportunity. The two-family support requirement excludes sparse and unknown cases. |
| Audit interval and seed | 15 simulated seconds, three default M2 windows. The default RNG seed is derived from the simulator seed with a scheduler-specific prefix. Set `audit_seed` for controlled experimental comparisons. |
| Pending capacity | 24 global and two per vehicle for the modeled 12-vehicle fleet. |
| Dispatch budgets | Four global, one per vehicle, and one audit in each fixed five-second simulation interval. Audits consume a global and per-vehicle slot as well. The individual budget prevents one vehicle from taking every slot. |
| Candidate lifetime | Ten simulated seconds from admission, capped by claim or evidence expiry. Two budget intervals allow short deferral while limiting stale work. |
| Claim dedup history | Up to 16 admitted claim IDs per active episode until their claim expiry. The scheduler rejects additional unique claims when that history is full. |
| Decision detail | The most recent 32 decisions. Cumulative nonzero counts remain available for the run. |

The queue dispatches by lane, then by admission order within the lane. If
admission is blocked by a full vehicle or global queue, the newest candidate
in the lowest strictly lower lane can be displaced. An equal-priority arrival
cannot displace earlier work. Each candidate blocked by a dispatch budget
contributes at most one deferral per budget interval. Vehicle dispatch
accounting survives same-ID reappearance within that interval. FIFO ordering
and per-vehicle quotas improve fairness within a lane. Sustained higher
priority demand can still starve lower lanes, and stale work can expire while
waiting.

## Contract and lifecycle

`marsnet.verification_candidate.v1` carries the run, vehicle, presence
episode, optional claim ID and scope, observation and evaluation times,
evidence references, behavioral doubt, evidence gap, usable families, route,
lane, basis, deduplication identity, creation and expiry, and selection
reasons. M3 references retain receipt time and distinct report time. Audits
record their interval index. Candidate IDs are unique within a run. A
vehicle-level advisory carries a null claim ID.

Use the following in-process methods under the engine's synchronization:

- `submit_verification_claim(claim, authority=...)` validates an explicit
  observation and returns a reason-coded decision. A claim ID is expected to
  identify an immutable observation in the trusted adapter. The authority
  allowlist represents the in-process trust boundary.
- `verification_snapshot()` reads an immutable, bounded pending view,
  interval usage, counters, and recent decisions. It reflects current
  eligibility without mutating accounting. The next reconciliation records
  removals. The disabled engine returns `None`.
- `dispatch_verification_candidates()` revalidates and removes candidates
  within budget, returning an immutable tuple for the caller. The caller
  receives a handoff and owns any future verification work.

Behavioral and audit routes each have one pending slot per active episode.
Elevated routes also remember the latest admitted evidence for each family,
so a dispatch does not requeue the same trigger. Claims retain admitted IDs
through their supplied expiry, including after dispatch or candidate expiry.
Accounting covers admission, duplicate, expiry, capacity rejection, budget
deferral, dispatch, invalidation, preemption, and explicit claim rejection.

Scheduler evaluation follows Stage 3B publications outside the packet path.
The [Stage 3D dashboard](DOUBT_VERIFICATION_DASHBOARD.md) observes the queue
and recent decisions through its opt-in state projection.
Admission, reconciliation, snapshots and dispatch use simulation time.
Departure ends the episode and invalidates its candidates. At handover,
a scoped claim must still apply. A traffic candidate must reference the
current eligible M2 window. A physical candidate can survive the handover
with a current, retained M3 observation in the same episode. Audit candidates
must retain both evidence references and known-low status. Paused time freezes
expiry and budgets, and consumer pulls return an empty tuple until resume.
SUMO reconnect reconciles pending candidates against the resumed presence and
evidence context. Reset and provider switches clear queue, budgets, episode
history and audit RNG state for a new run.

## Reproduce deterministic selection

Run from the repository root. The fixture exercises an explicit critical
claim when doubt is unavailable. The broader reference fallback lets the
replay exercise the audit route.

```python
from backend.core.engine import SimEngine
from backend.security.doubt.models import DoubtSettings
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.windows import WindowLengths
from backend.security.verification.models import ClaimImportance, ClaimObservation, VerificationSettings

sim = SimEngine(
    seed=14, traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(),
    evidence_settings=EvidenceSettings(),
    doubt_settings=DoubtSettings(m2_reference_scopes=("local", "regional", "global")),
    verification_settings=VerificationSettings(audit_seed=31, claim_authorities=("fixture",)),
)
result = sim.latest_doubt("V07")
claim = ClaimObservation(result.run_id, "V07", result.presence_episode,
                         "demo-critical", ClaimImportance.CRITICAL, 0, 8)
print(sim.submit_verification_claim(claim, authority="fixture").outcome)
print(sim.submit_verification_claim(claim, authority="fixture").outcome)
for tick in range(600):
    if tick == 350:
        sim.set_scenario("combined")
    if tick % 5 == 0:
        for candidate in sim.dispatch_verification_candidates():
            print(round(sim.t, 2), candidate.vehicle_id, candidate.route.value,
                  candidate.behavioral_doubt, candidate.priority_basis, candidate.audit_interval_index)
    sim.step(.1)
print(dict(sim.verification_snapshot().totals))
```

In the seed-14 run, the claim was admitted once and dispatched at T+0 with
unavailable doubt. The seed-31 RNG selected a V02 audit with doubt zero,
dispatched at T+20 in audit interval 1. A V07 elevated advisory with doubt .8
and an M3 basis dispatched at T+36.5. The scenario is a reproducible workload.
Eligibility reads the emitted evidence and claim contract.

## Performance and retention

The Windows benchmark used 12 built-in vehicles, simulator seed 14, audit
seed 31, adaptive M3, the full Stage 2 pipeline, and a Stage 3B profile that
allows global reference fallback. A 30-second normal warm-up preceded 60
seconds measured at .1-second steps. The enabled engine pulled once per
simulated second. Idle suppressed vehicle transmissions while allowing
movement and RSU beacons. Steady used normal traffic. Burst selected the
combined scenario. Queue saturation added three fresh typed claim fixtures
per vehicle every five seconds, with eight-second claim deadlines.

The timing columns report the median and p95 of the scheduler methods.
They start after the engine gathers the current Stage 3B results. Peak
retained bytes estimate the reachable queue, episode, counter, and
decision objects, counting shared objects once. Sampling occurred once per
simulated second and immediately after each saturation injection. Process
memory and larger fleets remain unmeasured.

| Workload | Offered packets | Observe median / p95 (µs) | Pull median / p95 (µs) | Peak pending | Peak retained bytes | Dispatched |
| --- | ---: | --- | --- | ---: | ---: | ---: |
| Idle | 177 | 39.0 / 107.3 | 21.4 / 145.1 | 0 | 8,827 | 0 |
| Steady | 3,759 | 374.5 / 553.6 | 345.8 / 568.2 | 1 | 10,704 | 3 |
| Burst | 22,959 | 391.0 / 595.4 | 359.4 / 817.9 | 2 | 15,445 | 15 |
| Queue saturation | 3,759 | 378.9 / 564.2 | 364.2 / 595.3 | 24 | 32,839 | 48 |

Saturation issued 432 explicit claims. Claim submission took a median
345.8 µs and p95 407.1 µs inside the scheduler. The full workload recorded
151 admissions, 284 capacity rejections, 240 once-per-candidate-per-interval
budget deferrals, 96 expirations, and three preemptions. The 48 handoffs
reached the global dispatch budget for the measured interval. The steady
run recorded 41 audit opportunities and three selected draws. The burst
run recorded 38 opportunities and three selected draws.

Across three alternating runs per setting, median 60-second workload wall
times with scheduling off and on were 0.556 and 0.573 seconds for idle,
0.859 and 0.934 seconds for steady, and 1.444 and 1.500 seconds for burst.
These measurements include the extra consumer pulls in enabled runs.

## Validation and limits

With scheduling disabled, all four legacy and adaptive status and report
hashes match Stage 3B checkpoint `7535436`. Paired runs with scheduling on and
off compare status, reports, packet outcomes, Stage 2C evidence, Stage 3B
results, and both existing RNG states. Validation passed 270 application
Python tests, including six native SUMO tests, 134 historical methodology
tests and 23 JavaScript tests, with zero failures or skips.

A native SUMO 1.27.1 lifecycle run recorded 12 handovers by T+45 and
invalidated 11 scoped claim fixtures. It also confirmed pre-departure
absence, preservation of an applicable claim and dispatch budget through
paused reattachment, and cleanup on reset.

Calibration requires controlled workloads and independent outcome evidence.
The shared simulator-time budgets cover selection and handoff. Future M4
must define claim identity, source authorization at its actual ingress,
verification completion, and the handling of results. Runtime priority
contains no simulator attack label or scenario identity.
