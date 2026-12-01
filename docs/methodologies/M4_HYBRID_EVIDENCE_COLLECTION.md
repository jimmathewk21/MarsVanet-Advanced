# Stage 4C independent observations and hybrid evidence collection

Stage 4C implements the collection primitives for the
[passive-first design](HYBRID_VERIFICATION_ARCHITECTURE.md). A delivered claim
can be inspected against delivered, time-applicable observations. An explicit
in-process caller can discover witnesses and send bounded queries. Stage 4D
provides a [pure experimental assessor](M4_MATHEMATICAL_CORROBORATION.md).
Stage 4E adds [live orchestration](M4_LIVE_HYBRID_VERIFICATION.md) as a separate opt-in.

## Synthetic environment and sensors

`research.synthetic_m4.environment` defines `ObstructionEvent` and
`SyntheticEnvironment`. Each event has a private identity, type, road/lane
rectangle and half-open simulation-time interval. The model represents a
collision-related blocked patch of lane. An empty event tuple models no
obstruction. Event expiry models clearance. Overlapping times with separate
extents model nearby events. Up to 32 event records are allowed. Labels can be
exported from this research module separately for offline evaluation.

`research.synthetic_m4.sensing` consumes a `SensorPose` and an authorized view
of active extents. It samples a caller-specified lane area on the research
harness's schedule, independent of claims. Coverage requires the area's
corners to be inside range and field of view, sufficient supplied visibility,
and a clear occlusion flag. Pose uses the MarsNet map position and heading.
Defaults are 90 m range, 120° field of view, visibility at least .50, 2% false
detection, 10% missed detection, delay up to .50 s, .25 m spatial uncertainty,
and 12 s lifetime. A separate seeded stream per source and episode produces
detection and delay draws. Per-run source state is capped at 32. The simulator's
existing mobility, packet and scheduler RNG streams are independent of this
model.

The sensor reports an obstruction estimate if a single visible extent fits
the sampled area and the detection succeeds. A completed empty scan can report
checked clear or a synthetic false detection. Occlusion, missed detection, a
partial extent and multiple extents within one scan produce unknown. The
initial sensor produces instantaneous coverage samples. Pose, rectangles,
visibility inputs and event schedules are synthetic proxies. The generator
does not change vehicle motion, create physical collisions or modify SUMO
routes. Road and lane IDs are declared geometry labels, so experiments must
choose consistent scopes across sensors and claims.

## Truth and delivery boundaries

```text
research world -> sensor -> local capture history -> modeled delivery -> repository
      |
      +-> offline evaluation labels
```

The engine supplies pose, current episode, clock and network endpoints.
Runtime evidence code receives immutable capture or coverage records. It has
no environment reference. The query handler reads only retained device
captures. It never performs retrospective truth lookups. The wire contracts
reject fields for hidden event IDs, scenario labels and research correctness.
Relabeling identical environmental geometry produces identical capture bytes.
A test disables environmental reads during passive lookup, witness discovery
and the active round trip.

## Observation and passive lookup

`marsnet.observation.v1` has a source-scoped observation ID and a root key
`(run, origin, presence episode, capture ID)`. The body also carries sensor ID,
predicate, coverage interval, capture time, earliest available time, expiry,
quality, spatial uncertainty, lane/coordinate frame and a footprint. The
reading is `obstruction`, `checked_clear`, `unknown` or `hearsay`. An
obstruction carries an estimated extent. Checked clear requires an affirmative
coverage record. Hearsay declares no capable coverage. Delivered observations
wrap the body with trusted receipt metadata and, for retransmissions, bounded
relay receipts. The caller must first register its capture through the trusted
sensor boundary. Direct ingress binds the payload to that history and to the
actual simulated source/episode. A relay requires a previously delivered,
identical root. Relays add provenance to a single record. These are simulation
identity checks, without credentials or sensor attestation.

`ObservationStore` indexes by road/lane, source, observation ID and root.
`passive_evidence(claim_key)` resolves a real Stage 4B claim, searches the
bounded lane index, and returns separate `usable`, `ambiguous` and `unknown`
tuples. Lookup uses the claim's observed time plus reported time uncertainty,
clipped to validity. An applicable obstruction needs its estimated extent and
spatial uncertainty within the claim area. A checked-clear observation must
cover the entire spatial and temporal scope. Partial geometry, disjoint
detections inside a broad claim, and lane evidence offered for an
identity-specific accusation are ambiguous. Different lanes and time windows
stay outside scope. A clear scan after an event ends does not address an
earlier claim. Unknown readings, hearsay and absent deliveries never furnish
negative evidence. Usable here means geometrically and temporally applicable.

## Discovery and explicit active collection

`potential_witnesses(claim_key)` scans bounded historical coverage descriptors.
It uses capture-time pose, capability, footprint, interval and presence
episode. It excludes the claimant and sources already represented by usable
delivered roots. It ranks currently associated witnesses and full coverage
first. The result includes reachability separately from capability. It never
reads a retained sensing result to rank a witness. An associated witness can
still experience policy drops, loss or congestion. Separate vehicle IDs do
not certify independence.

- `marsnet.witness_query.v1` binds run, query ID, investigation reference,
  witness and episode, neutral predicate and lane geometry, observation
  interval, requested `captures` field and deadline. The explicit send
  validates the claim scope, available witness and bounds. A modeled drop
  consumes the attempt without creating an outstanding request. A query ID
  and an investigation/witness/episode tuple cannot be offered again in that
  run. No retries or automatic escalation are scheduled.
- `marsnet.witness_reply.v1` binds the query, responder, episode and response
  time. It returns a bounded bundle of applicable retained captures or a
  reason-coded unknown or refusal. A reply received before the deadline
  must match the actual delivered source and the outstanding query. Each
  capture must match local retained history. The receiver validates the whole
  bundle before admitting any entries. It returns each admission disposition,
  so a bundle can have a mix of accepted, duplicate, or capacity results.
- The observation and reply paths use V2I. A query uses the RSU's existing I2V
  route to an associated vehicle. All reuse non-safety `APP_DATA` on modeled
  UDP destination port `9010`. Actual packet processing applies M1, the
  applicable M3 vehicle-source meter, existing routing, RSU capacity and radio
  loss. The M2 victim-bound enforcement scope and the M3 safety parser are
  unchanged. The optional M2 feature collector sees these offers, and added
  traffic can change its evidence, downstream doubt or other packet outcomes.
  A dedicated Stage 4C loss stream uses the same loss probability. Existing
  Stage 4B and legacy network RNGs remain independent. Stock scenarios offer
  no Stage 4C traffic.

## Configuration, bounds and lifecycle

Opt in with `SimEngine(application_settings=ApplicationSettings(),
collection_settings=CollectionSettings())`. Drive the optional sensor using
`sensor_pose(source)` and `retain_sensor_capture(capture)`, after its
`available_at` time. Observations and replies may enter the repository only
through successful modeled delivery. No dashboard or HTTP endpoint runs this
workflow. The repository remains passive when polled or left idle.

| Bound | Default |
| --- | --- |
| Local sensor history | 192 captures, 24 per source, 16 captures offered per simulation tick |
| Delivered repository | 128 observations, 16 per source, 192 KiB wire-equivalent charge |
| Root and receipt deduplication | 512 remembered roots and observation IDs per run, up to four unique relay receipts per root |
| Discovery and outstanding queries | 192 coverage records scanned, eight candidates returned, 16 outstanding queries |
| Query deduplication and time | 128 attempt IDs per run, deadline at most five seconds from send and within claim expiry |
| Wire sizes and network work | 1,536 bytes per observation, 768 per query, 4,096 per reply, four captures per reply, eight Stage 4C offers per tick |

Limits can be reduced for experiments and are validated against hard ceilings.
Stage 4B has a separate budget. Live records expire deterministically and
capacity rejects new entries instead of evicting unrelated live ones. Root
and query deduplication retire identities until reset. Per-tick work scans
only bounded history, delivered records and outstanding queries. Claim or
candidate lookup does not advance the clock or mutate evidence. These limits
are isolated collection controls. Stage 4E will define shared session and
network budgets.

Historical delivered evidence can remain applicable across handovers and
after departure until its own expiry. New arrivals get new episodes, and an
old-episode query cannot be answered by a reappearing vehicle. A departing
witness's outstanding query becomes unavailable. An unreachable witness or
late/dropped reply contributes no evidence. Pause and SUMO disconnect freeze
simulation time and stop offers. Same-provider reconnect keeps eligible
history and outstanding queries. Provider switch or reset clears the run's
evidence, queries, identities, budgets and random stream. The observation
and query bounds are independent of dashboard polling.

## Deterministic demonstrations and reproduction

The [Stage 4F scenarios](M4_DASHBOARD_AND_SCENARIOS.md#deterministic-demonstrations)
combine these capture and transport paths with Stage 3 scheduling and live
verification outcomes.

Run `python -m unittest tests.unit.test_m4_evidence_collection -v`.

| Fixture | Collection result |
| --- | --- |
| Passive before claim | Two source-scoped detections are published before V01's claim. Both return as usable with zero query attempts. |
| Explicit active | One observation is already delivered. A second eligible witness receives an I2V query and sends its retained observation V2I. Both roots then appear in the lookup. |
| Checked clear | Two observers scanned a genuinely empty lane at the claim time. Both checked-clear records are applicable opposing evidence. A later clear scan is excluded from an earlier claim. |
| Unknown | Occlusion removes capability. A missed scan, lost query and an explicit unknown reply add no usable negative evidence. |
| Relays | Two different relay endpoints forward an existing root. The lookup retains one capture and both relay receipts. |

Run `python -m scripts.check_replay` for the default hashes. Full validation
also uses `RUN_NATIVE_SUMO=1`, `python -m unittest discover -s tests -q`, the
historical suites listed in the README, and `node --test
tests/frontend/test_dashboard_ui.js`.

Validation passed 307 application Python tests, including eight native SUMO
cases, plus 134 historical Python tests and 27 JavaScript tests. The final
runs had zero failures or skips. With SUMO 1.27.1, the new native test
covered pre-departure state, I2V query delivery, disconnection and pause,
same-provider reconnect, V2I reply ingestion, and provider-change cleanup.

All four default replay hashes match `c201aad`. Paired 600-tick legacy and
adaptive runs used M2 evidence, Stage 3 and Stage 4B with Stage 4C disabled.
They matched on status, reports, forwarding, mitigation, reputation,
confidence, packet outcomes, traffic evidence, doubt, scheduler decisions
and handoffs, Stage 4B claim outcomes, and existing RNG states. The explicit
collection fixture also confirms that I2V queries, V2I observations and
replies leave the original Stage 4B and legacy radio streams untouched.

## Measured cost and network impact

The isolated timing fixture used the seed-14 built-in fleet, 12 repetitions
of local capture for all 12 vehicles, and four active rounds per repetition.
Each active round returned one obstruction observation. The full lookup
fixture indexed 128 same-lane captures. Times are wall-clock microseconds
measured with a monotonic timer around each operation.

| Operation | Median | p95 |
| --- | ---: | ---: |
| Synthetic sensor sample | 22.0 | 35.2 |
| Observation decode and validation | 41.6 | 61.2 |
| Local capture validation and retention | 75.2 | 121.6 |
| Repository admission after validation | 3.5 | 5.1 |
| Passive lookup, empty to four delivered observations | 20.1 | 23.7 |
| Passive lookup, 128 same-lane observations | 430.6 | 455.4 |
| Historical witness discovery | 68.6 | 89.1 |
| Query validation and modeled delivery | 143.1 | 177.2 |
| Witness reply assembly | 54.0 | 66.6 |
| Modeled reply delivery, validation and admission | 144.9 | 170.5 |

The median payloads were approximately 665 bytes per observation, 354 bytes
per query and 839 bytes per single-observation reply. The saturated memory
fixture retained 192 local captures, 128 delivered records, and 512 root IDs
with a 70,430-byte repository wire charge. `tracemalloc` reported 650,462
retained bytes and 1,105,021 peak bytes, falling to 293,115 bytes after
live data expiry. These are incremental Python allocations in the fixture.

A six-simulated-second burst added 480 observation offers and 301,416 bytes
on V02's association. The harness offered eight observations immediately
after each ordinary simulation tick. At 2 Mbps, 479 offers (300,777 bytes)
arrived. At .25 Mbps, 262 offers (163,714 bytes) arrived, with 217 congestion
drops and one radio-loss drop. All four paired cells delivered 274/275 safety
packets, 83/84 telemetry packets and 14/14 beacons. Lower capacity reduced
observation delivery in this ordering and workload. Results do not establish
enabled-mode parity for other offer orderings, loads or fleet sizes.

To repeat, use the unit fixture builders with zero modeled loss for timing,
read timestamps around the operations listed, and repeat with fresh engines.
For the burst, use seed 14, the default loss probability, and a capture
lifetime of .19 s. Advance 60 ticks of .1 s and publish eight scoped reports
from V02 after each tick. Record traffic type, outcome, size and cause from
the modeled packet hook. Compare against the same run without those reports.
