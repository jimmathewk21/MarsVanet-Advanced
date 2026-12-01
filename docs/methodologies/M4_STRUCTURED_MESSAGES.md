# Stage 4B structured messages and claim infrastructure

Stage 4B establishes the delivered-message and claim boundary for the
[passive-first hybrid architecture](HYBRID_VERIFICATION_ARCHITECTURE.md).
The runtime stores validated assertions, with no observation collection or
verification outcomes. Components live under `backend/security/m4/`. The
simulator owns serialization, time, identity binding and the network model.

## Configuration and transport

Python callers opt in at engine construction with
`SimEngine(application_settings=ApplicationSettings())`. The normal server,
legacy HTTP contracts, default scenarios, and existing `SAFETY` parser remain
under their original configuration. No scenario generates Stage 4B messages.
Offer bounded UTF-8 JSON bytes through the in-process method
`send_application_message(source, associated_rsu, wire, relayed=False)`.
Construct `run_id` from `traffic_generation`, `episode` from
`application_episode(source)`, and timestamps in simulation seconds.

All five semantic classes use the explicit `application_data` transport.
The experimental ingress carrier is modeled as vehicle-to-RSU `APP_DATA`,
UDP destination port `9010`. This port is internal to the opt-in carrier.
The standard packet schema and its policy preview continue to describe the
existing packet categories. Configure M1 with wildcard traffic and an exact
UDP destination port to target Stage 4B packets. The actual path reuses M1
selection, applicable M3 non-safety meters, route and RSU capacity, and modeled
loss. The existing M2 enforcement matches `UDP_FLOOD` and `TELEMETRY` in its
victim scope. Stage 4B routes exclusively to RSUs and adds no victim-bound
traffic. M2 traffic collection sees offered `APP_DATA` when enabled. The
carrier uses a separate seeded loss stream and emits no map pulses. Existing
RNG streams, safety classification and forwarding precedence retain their
definitions. Real offered traffic can still consume shared capacity.

`send_application_message` checks payload size, endpoint and tick capacity
before offering. It parses and ingests only after successful modeled delivery.
Drops leave no claim. For future witness traffic, use a non-safety I2V channel
for an RSU's query and V2I application data for the vehicle's response. Apply
existing M1, applicable M3 and RSU budgets, with separate request and response
limits. Review transport and victim-path M2 coverage before enabling any V2V
witness offers. Stage 4B has only an in-process ingress. Stage 4C implements
the [I2V/V2I evidence transport](M4_HYBRID_EVIDENCE_COLLECTION.md).

## Wire contracts

`marsnet.message.v1` requires exactly `schema`, `message_id`,
`semantic_class`, `transport_class`, `run_id`, `source_id`, `episode`,
`created_at`, and `payload`. The transport class is `application_data`.
Identifiers are 1–64 ASCII alphanumeric, dot, colon, underscore or hyphen
characters, starting with an alphanumeric character. JSON objects reject
unknown and duplicate fields, and numerical fields are finite and bounded.

| `semantic_class` | Payload |
| --- | --- |
| `casual` | `text`, up to 256 characters. |
| `routine_telemetry` | `sampled_at` and `speed_mps`. This is application telemetry. |
| `factual_claim` | A typed `marsnet.claim.v1` assertion. |
| `emergency_claim` | The same contract with `requested_urgency: true`. |
| `accusation` | The same contract with `values.subject_id` identifying the subject of the asserted obstruction. |

The claim payload requires `schema`, `claim_id`, `event_type`, `scope`,
`observed_at`, `valid_from`, `expires_at`, `predicate`, `values`, and
`requested_urgency`. Optional fields are `time_uncertainty` (0–5 seconds,
default zero) and `supersedes` (prior admitted ID in the current namespace).
Both event type and predicate are `collision_lane_obstruction`.
`scope` requires `coordinate_frame: "marsnet_map_m"`, `road_id`, `lane_id`,
and `[min_x, min_y, max_x, max_y]` in `bounds`. `values.blocked` is a
boolean. A road and lane are asserted application identifiers. This stage
validates syntax and extent ordering without identifying an actual event or
mapping the asserted lane to a provider-specific road network.

The immutable claim key is `(run_id, source_id, episode, claim_id)`.
The origin comes from the validated envelope bound to the actual simulated
sender and its current episode. Ingress creates its own sender, episode,
RSU and receive-time record. A SHA-256 digest covers normalized claim
content, semantic class and key. It checks content identity within the
simulator. The current identity model provides neither real-world credential
verification nor Sybil resistance.

Relays require a matching live claim pre-registered by direct delivery.
They present the original envelope, preserve the immutable claim and digest,
and receive a separate relay receipt using the actual relay endpoint. A
direct duplicate returns the original receipt, even with another message ID.
A digest conflict returns `claim_id_conflict`. A correction uses a new ID and
an explicit `supersedes` reference. It replaces the prior claim only on
successful admission. A superseded ID cannot branch or be recreated. Claim
and message identities carry no observation identity or hidden event ID.

## Emergency authority and scheduler boundary

Sender urgency is recorded separately. The default issuer allowlist is empty.
`IssuerPolicy` binds a trusted in-process issuer name to a policy revision,
authorized source IDs, ingress RSU and road. The current RSU must still match.
An explicit `grant_application_criticality` call for an eligible emergency
claim can issue one immutable grant, scoped to the exact claimed area and
expiring no later than the claim. Quotas allow up to two grants per issuer
and one per source in each fixed five-second simulation interval. At most
eight issuer policies with up to twelve source IDs each are supported.
Authority data and ingress provenance are generated internally. Accusations
and urgency requests do not trigger penalties.

`application_critical_handoff(key)` is a typed, read-only adapter for an
unexpired, applicable grant. It returns the issuer and a Stage 3
`ClaimObservation` with current run, original vehicle episode, claim ID,
observation time, expiry and RSU scope. A future consumer will also need the
issuer in the Stage 3 scheduler allowlist. Stage 4B never submits to or
dispatches from the live Stage 3 scheduler.

## Registry and lifecycle

| Experimental default | Limit |
| --- | --- |
| Wire payload | 2,048 bytes per offer |
| Claim validity and message age | Up to 30 simulated seconds |
| Live claims | 128 total and 16 per source |
| Live claim wire-equivalent charge | 128 KiB total, including message envelope bytes |
| Run-local identity ledger | 512 admitted keys total and 64 per source |
| Processing | Eight offers per active simulation tick, including setup and ingress rejections |

The bounded identity ledger retains keys, digests and supersession markers
until reset. This keeps expired IDs from being reused with different content.
It intentionally rejects further unique claims when full. Live records are
removed on expiry, departure or successful supersession. Live claims are not
evicted to make space for unrelated arrivals. These caps partition serialized
payload accounting and metadata counts. Python object memory is measured
separately. Meaningful ordering and validity use simulation time.

`application_claim(key)` and `application_claims_for_source(source, episode)`
return immutable data for the current run and episode. An arrival creates an
episode. Departure removes live claim records, and same-ID reappearance gets
a fresh episode. Handover preserves registry state while invalidating critical
handoff applicability outside the granted RSU. Pause freezes time and blocks
new delivery. Same-provider SUMO reconnect preserves applicable records. Reset
and mobility-provider changes clear the registry, deduplication, authorization
quotas and M4 RNG for the new run.

The [Stage 4F dashboard](M4_DASHBOARD_AND_SCENARIOS.md) also reads a bounded
archive of expired, superseded and departed claim metadata and validated
relay receipts. Archived entries are available for inspection only.

## Reproduce the boundary checks

Run `python -m unittest tests.unit.test_m4_messages -v` from the repository
root. The `message` and `wire` helpers create small deterministic fixtures.
For example, at T+0 V01 can deliver `c1` directly to its associated RSU.
Repeating it prints `duplicate`. V02 can relay the same envelope and the
original receipt still belongs to V01. Changing `blocked` under `c1`
produces `claim_id_conflict`. Sending `c2` with `supersedes: "c1"` and a valid
payload replaces `c1`. A typed emergency initially produces no handoff.
An isolated configured issuer can grant it, and a separate Stage 3 test
scheduler accepts the resulting typed `ClaimObservation`.

The native lifecycle test runs with `RUN_NATIVE_SUMO=1`. The full regression
uses `python -m unittest discover -s tests -q`, both historical baseline
suites from the README, `node --test tests/frontend/test_dashboard_ui.js`,
and `python -m scripts.check_replay`. The current experimental scope is the
modeled 12-vehicle fleet.

Validation passed 291 application Python tests, including seven native SUMO
tests, 134 historical Python tests, and 27 JavaScript tests. The final suites
had zero failures or skips. SUMO 1.27.1 verified pre-departure state, modeled
delivery, pause and same-provider reconnect, and clearing on a provider change.

Paired replay against `fa64759` compared legacy and adaptive runs over 600
ticks each with Stage 2 and Stage 3 enabled and application ingress disabled.
Status, report, packet outcomes, M2 evidence, doubt, scheduler state and all
three existing RNG states matched. Each mode completed identical critical,
elevated and audit handoffs. The four status/report replay hashes matched.

## Measured cost

On Windows, a seed-14 run used the built-in 12-vehicle fleet, zero modeled
loss, and four repetitions of 128 accepted claims. The measurements used
alternating factual claims, emergency claims and accusations, with eight
offers per tick. A wire payload measured 549 bytes at the median (530–596).

| Operation | Median | p95 |
| --- | ---: | ---: |
| Strict parse and validation | 36.1 µs | 50.0 µs |
| Registry admission after parsing and digest calculation | 3.5 µs | 5.8 µs |
| Full modeled send, post-delivery ingress and registry admission | 98.7 µs | 134.6 µs |
| Full path for a duplicate after saturation | 124.4 µs | 142.3 µs |
| Registry expiry and departure checks at 128 live entries | 11.3 µs | 22.0 µs |

A separate `tracemalloc` fixture filled the ledger with four batches of 128
claims expiring between batches. With 128 live claims and 512 remembered
identities, the live wire-equivalent charge was 68,418 bytes. Traced Python
allocations were 318,345 bytes retained and 574,892 bytes peak, with 187,046
bytes remaining after the live claims expired. This is incremental Python
allocation in the fixture, including bookkeeping. It does not measure the
whole process or larger fleets.

To repeat, use the test fixture builder with the settings above. Time
`parse_message`, registry admission with precomputed immutable claims, and
the public `send_application_message` using a monotonic clock. Cycle through
associated sources, advance one tick between eight-offer batches, and repeat
with a fresh engine. For the memory fixture, start tracing before creating
an empty ingress and compare live, peak and post-expiry allocations.
