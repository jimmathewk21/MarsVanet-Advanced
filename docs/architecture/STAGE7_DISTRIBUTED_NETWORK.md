# Stage 7 distributed network integration and system validation

Stage 7A architecture and readiness, 14 December 2026. Baseline `5c7bbea` is
the direct successor of `28f2a97` and contains the Stage 6 conditional closure.
Stage 7A authorizes architecture and planning. The design and budgets below
are proposals for evaluation. The [implementation roadmap](../development/STAGE7_ROADMAP.md)
defines delivery gates. Stage 7B and later implementation await separate direction.

## Standalone operation and native integration

The normal MarsNet application starts and runs directly on Windows. Its normal
entry point, built-in mobility, simulated RSUs and controller, forwarding and
enforcement, local API and dashboard must work without a VM, WSL, Docker, remote
controller or opt-in research component. Native SUMO remains an optional
mobility provider. Verify fresh defaults and the ordinary Windows launch and
workload through their existing entry points at portable integration milestones.

The approved single policy/publication authority, local OVS enforcement and
bounded authorized RSU caches still define the native integration. Normal
Windows operation uses the existing modeled forwarding and policy path.
Virtualization or a Linux host is reserved for integration and scientific
validation that needs the native networking stack. The existing powered-off
testbed remains available for deferred 7B qualification.

| Portable boundary | Keep outside the standalone dependency chain |
| --- | --- |
| Observations and policy decisions | Use small typed observation and decision contracts with explicit scope, version and timing. Reuse the existing engine and policy helpers. Put Ryu events, OpenFlow messages, OVS port/counter reads and kernel association events in optional adapters. Test both supported fields and explicit unavailable inputs. |
| Actuation and evidence | Distinguish an emitted decision, switch acknowledgement and receiver-observed effect. The simulator or a double implements portable tests. Real OVS flow and meter effects, other switch semantics and wireless receiver results require the native adapter and lab evidence. |
| Publication and ownership | Keep authorization, revision checks, bounded cache and resync logic independent of the host OS. Exercise the same contract in process and over optional loopback transport. Actual infrastructure identities, association binding and remote delivery require the native integration. |
| Mobility and instruments | Preserve built-in mobility and the optional TraCI provider. Inject association observations and timestamp/correlation data through their interfaces. Clock quality, timestamps and packet observations must retain their origin, especially across hosts. |

Install or load Mininet, Mininet-WiFi, its Linux wireless modules and namespaces,
OVS, and the historical Ryu/Python/Eventlet controller environment only for the
applicable native lane. Ryu/Python/Eventlet compatibility is a controller-runtime
requirement for that lane. It is separate from the Windows application's Python
runtime. Cross-RSU transport and timing instrumentation can be implemented
portably. Acceptance of integrated native publication still requires an actual
authorized remote read under the declared native workload. Keep Linux results,
Windows loopback results and simulation results separately labeled. This
boundary changes dependencies and sequencing while preserving the serving
contracts, security gates and [budget definitions](#provisional-performance-and-resource-budgets).

### Stage 7C portable enforcement boundary

The simulator and its read-only packet preview use
`backend.security.enforcement.decide` to resolve already-qualified M1, M2 and
M3 inputs. The engine still supplies packet and behavioral observations through
the existing packet validation, M2 detector and M3 plausibility paths. It owns
association, its simulation clock, mitigation expiry, independent token debits
and packet outcomes. The shared decision records the winning rule, independent
meters and applicable deadline. Preview retains its existing HTTP shape. A
simulated delivery result describes modeled packet treatment.

`ObservationRef` carries admitted producer, generation, sequence and observation
time. `ActionRequest` adds a target, rule, action, optional rate and exclusive
deadline. `ActionBoundary.submit` is a synchronous seam for a future optional
adapter. The caller authenticates and authorizes the producer, assigns clock and
scope, serializes the stream and fences the previous generation. The boundary
checks scope, deadline and one bounded sequence watermark before calling the
adapter. A valid new sequence is consumed even on failure. A single submission
targets one action. Any native expansion of a multi-meter decision must
preserve each independent budget. A request, an ACCEPTED receipt and an APPLIED
receipt are distinct. Independent receiver evidence remains a separate input.
The serving hot path uses the shared evaluator directly under the engine's
existing synchronization.

## Existing implementation and gaps

| Area | Reusable implementation and evidence | Remaining integration work |
| --- | --- | --- |
| Vehicles, RSUs, mobility | `backend.network.vehicle` and `backend.core.engine` model per-vehicle enforcement state, RSU association, handover, independent policy budgets and shared capacity. Built-in mobility and `backend.mobility.sumo` use the existing mobility contract. Windows SUMO 1.27.1 has recorded reconnect, handover and reset coverage. | RSUs in the integrated application are simulated objects. There is no standalone RSU service, native association-to-policy adapter or deployed handover ownership protocol. Native SUMO supplies movement through TraCI. Its modeled handover does not prove native OpenFlow forwarding or wireless association. [Project structure](PROJECT_STRUCTURE.md) · [SUMO evidence](../progress/SUMO_RELIABILITY.md) |
| Native enforcement | The separate Mininet-WiFi benchmark builds two APs and a wired OVS backbone, checks OpenFlow 1.3, DPIDs, ofports and associations, and launches supported historical Ryu trials individually. Existing controller code and retained artifacts cover useful antecedents. The repository records user-reported Ubuntu connectivity for the older M3 topology after manual intervention. | The common adapter's startup and runtime behavior still need target-host confirmation. The historical controllers have different match, pipeline and telemetry contracts. The repository lacks a validated combined native M1–M3 adapter for the integrated policy. Source compatibility and barrier acknowledgements do not establish receiver outcomes. [Benchmark](../../research/benchmarks/README.md) · [Historical M3 evidence](../../research/baselines/Methodology3/README.md) |
| Security and evidence | M1 rule selection, M2 rate enforcement and optional structured evidence, M3 legacy/adaptive scoring, Stage 3 doubt and scheduler, M4 delivered claims and typed witness query/reply, provenance grouping and bounded passive-first sessions all exist. Existing incident admission separates qualified evidence from simulated truth. | Add native observation, authority and actuation adapters when the verified native inputs exist. Modeled M4 wire records and simulation correspondent checks do not provide network authentication. Native evidence still requires compatible scopes and provenance. [Project structure](PROJECT_STRUCTURE.md) · [Live M4](../methodologies/M4_LIVE_HYBRID_VERIFICATION.md) |
| Intelligence and synchronization | Stage 5 has immutable revisioned candidate snapshots, bounded identity and incident state, cached regional publications, a serving-RSU scope check, and in-process adjudication. The engine owns synchronization. M4 stages work outside the engine lock and validates generation, scope and freshness before committing the result. Regional profile snapshots can be published offline. | `stage5_component_result` accepts a modeled RSU name from a trusted in-process caller. There is no remote principal, authenticated publication transport, per-scope replay protection, cross-process cache reconciliation or timed remote read. The local locks, revisions and caches remain useful; their semantics need explicit network boundaries. [Stage 5 handover](../development/HANDOVER.md) · [Stage 6 closure](../research/STAGE6_CLOSURE.md) |
| APIs, dashboard and measurement | The loopback server projects selected M2, Stage 3, M4 and Stage 5 records through the serial state poll. The benchmark retains controller logs and packet evidence separately. Existing pure metric definitions and reproducible local experiments can be reused. | Keep existing APIs local. A separate internal read path needs scope enforcement, correlation identifiers across producers and consumers, clock uncertainty, queue/transport/remote-read cut points, and reason-coded missingness. Native monitoring may project the same bounded read models with clear simulated/native provenance after the contract is validated. [User guide](../USER_GUIDE.md) · [Benchmark metrics](../../research/benchmarks/README.md#metrics-and-collection) |

## Recommended placement and coordination

Use one logical controller authority and a controller-mediated intelligence
service for the first native slice. Keep forwarding at OVS and retain scoped
read caches at authorized RSU components. Start with one controller process,
two emulated AP/RSU domains and one OVS backbone. An RSU component means an
adapter with a configured principal and scope. Its transport can be exercised
as a separate process before any dedicated physical hardware is introduced.

| Coordination model | Availability and complexity | Proposed use |
| --- | --- | --- |
| Central processing and reads | Single source of order and authority. Continuous remote reads unnecessarily couple consumers and enforcement to link and controller latency. | Use central authority for ownership, authorization, rule compilation and reconciliation. |
| Direct RSU distribution | Can avoid a network hop for peer exchange. Introduces peer ACL and trust configuration, replay state, overlapping scopes and conflict handling at each receiver. | Defer peer exchange until measured demand and availability justify the complexity. |
| Controller-mediated publication with local caches | One authority for each stream, bounded scope fan-out and local availability for admitted results, with a clear controller failure boundary. | Recommended first design. Introduce a second controller only with an explicit single-writer fencing design and demonstrated need. |

```mermaid
flowchart LR
    V[Vehicles and mobility] --> A[RSU ingress and OpenFlow switches]
    A -->|Qualified observations and association| C[Controller and policy authority]
    C -->|Versioned rules and meters| A
    C --> E[Evidence, doubt and optional M4]
    E --> P[Scoped publication service]
    C --> P
    P --> R[Authorized RSU result caches]
    P --> M[Local monitoring and research measurements]
```

| Component | Responsibility |
| --- | --- |
| Vehicles and mobility | Send the existing safety and opted-in factual application messages. Supply movement and association test inputs. A vehicle can report observations; it cannot publish authoritative policy, trust, incident or ownership state. Mobility/test truth stays outside runtime evidence. |
| RSU adapters | Bind ingress and association to configured ports and an authorized scope. Timestamp and qualify local observations, report counters, and cache only currently authorized summaries. Requests and reports carry measured ingress context and provenance. |
| OVS/OpenFlow switches | Enforce installed flow rules and meters, report statistics, and honor explicit rule lifetime behavior. The adapter must confirm matching, precedence and actual packet treatment. Multiple owners' rate budgets and safety exceptions must remain equivalent to the agreed policy for the supported slice, including burst behavior. A single strictest rate alone does not demonstrate that equivalence. |
| Controller and M1–M3 | Keep the approved M1 rule selection and M2 meter/block semantics in the controller policy layer. Reuse existing M2 detector and M3 checking/reputation logic through narrow adapters. One authoritative writer per subject and policy plane coordinates state and programs OVS. Maintain per-rule owner and revision correlation for reconciliation. |
| Evidence, scheduling and M4 | Retain bounded evidence by purpose and provenance. Stage 3 decides eligibility, priority, expiry and budgets. Live M4, when opted in, uses delivered claims and passive-first collection and issues advisory dispositions. Schedule collection and computation separately from enforcement and retain offline adjudication outside runtime. |
| Publication and Stage 5 | Publish ready scoped results asynchronously from immutable snapshots. Stage 5 remains an opt-in shadow producer; regional Beta retains the deterministic fallback. Publish an admitted result independently of unrelated M4 work or optional inference. |
| Monitoring and research | Reuse bounded read projections, preserve the localhost dashboard control boundary, record source and observation cut points, and export aggregate or approved scoped records. Keep exploratory fixtures, experiment labels and final held-out data outside serving. |

A fresh run still enables M1, M2 and legacy M3. M1 applies existing enabled
rules; its bundled example remains inactive. Deterministic adaptive M3 remains
selectable. Stage 3 and live M4 keep their current opt-ins, Stage 5 continues
in shadow, and rejected candidates remain offline. The native slice advances
only where it preserves the existing policy for the selected traffic classes.
The parity checks must preserve static DROP precedence, the M2 monitored
traffic scope, and the existing M3 safety-traffic meter exception. An explicit
static rule can still apply to safety traffic under the existing M1 contract.

## Distributed intelligence contract

1. **Authorization and data minimization.** Use mutually authenticated service
   sessions over an isolated management network and an explicit role, publisher,
   record-type and scope allowlist. Map the authenticated identity to an RSU or
   controller role; verify current serving ownership per subject read and write.
   Keep vehicle identity separate from infrastructure credentials. The initial
   contract admits only scoped summaries and region aggregates. Raw evidence and
   detailed histories stay with the authority under a separate, audited access
   policy. The receiving RSU gets the minimum state required for its current
   authorized duty. Caches cannot grant access after scope changes. Dashboard
   polling uses read projections rather than a distribution endpoint.
2. **Envelope and ordering.** Use a typed, bounded schema with schema version,
   issuer and role, record kind, scope and opaque subject or regional key,
   controller-issued epoch and owner generation, monotonic authority revision per
   stream, observation and issue times, expiry, origin/evidence provenance or
   reference, and validity state. Include base revision for incremental patches.
   Serving enforcement state and shadow or advisory results have distinct types
   and permissions. Bind envelope integrity to the authenticated authority and
   session. An RSU may submit scoped inputs; the controller issues authoritative
   revisions. The controller alone advances an authorized epoch. Persist the
   authority generation outside ephemeral caches, or require a deliberately
   reissued authenticated epoch and complete reconciliation before serving after
   state loss. Timestamp order does not confer authority. Define clock uncertainty
   and treat ambiguous expiry conservatively. Preserve original observation
   freshness when reforwarding.
3. **Update and cache semantics.** Send current state on change and bounded
   freshness/status updates. Prefer compact whole-record replacements first;
   introduce field-level patches only when measured bytes justify them. Exact
   authenticated duplicates are idempotent. Discard old epoch/revision and reject
   a different payload under the same accepted revision. A patch with a missing
   base or a revision gap in a stream that requires ordered deltas marks that
   stream stale and requests a scoped snapshot. An independently valid complete
   replacement can close a gap, with gap diagnostics retained. Apply updates
   atomically to the local scoped view; do not merge independent writers by wall
   time. Store only the latest authorized entry per key and a bounded replay and
   resync record. Coalesce superseded summaries, count dropped and coalesced
   records, and preserve control capacity for revocation/ownership changes and
   deadline-bearing policy actions.
4. **Expiry, recovery and resource limits.** Enforce per-kind freshness and
   configured maxima independently of message arrival. Invalidate remote cache
   authorization when a lease ends, scope changes or an epoch is revoked. A lost
   revocation cannot extend the old lease. Retain a bounded replay watermark or
   require a new authenticated snapshot before reaccepting state after eviction.
   On reconnect reauthenticate, reacquire roles and current scope, and request a
   versioned current snapshot for authorized keys. Replace that partition at a
   validated snapshot boundary, report stale/unavailable for omissions, and then
   apply newer deltas. Use bounded retries, jitter and queue limits. Do not
   persist authorization indefinitely or use stale state to lift an active rule.

The transports and schema are proposals. Start with one direct client/service
connection per authorized component using standard library or existing
maintained facilities where practical. Choose exact framing, TLS library,
credential lifecycle and revocation with the owner before network exposure.
Existing project version fields and scope models should inform the adapter.

### Stage 7D portable publication

`backend.core.rsu_intelligence.open_rsu_publisher` is the trusted simulator
entry point. The controller opens one stream for a fixed RSU, run generation,
reader capability, explicit record keys and a lease of at most 120 simulation
seconds. Individual subjects must currently belong to the RSU. A modeled
association change advances an internal epoch and fences old subject grants,
including a departure and return to the same RSU. A run reset fences the old
generation. Regional reads require their own explicit grant. Authorization
checks current ownership at capture and read. The caller serializes stream
operations in the simulator clock domain.

The `marsnet.rsu.intelligence.v1` envelope carries issuer, RSU, stream and
generation identifiers, revision, issue time, and either a full scoped
snapshot or a single complete replacement or withdrawal. Typed keys and
closed scalar projections determine classification. Every retained record
has an expiry and Stage 7C observation provenance (source, generation,
source revision and observation time).

| Record | Classification and projected data |
| --- | --- |
| Serving | Existing M3 mode, score/confidence where present, M2 state and deadline, and M3 rate cap. This describes modeled subject state. It supplies no new enforcement command. |
| Traffic | Research. Existing Stage 2C scoped evidence status, quality, coverage and validity. No per-feature values or history. |
| Candidate | Research. Existing opt-in Stage 5 score, published confidence and outcome. |
| Regional | Research. Existing Stage 5 regional rate, Alpha and status where already published. Missing regional support remains missing. |
| M4 | Advisory. Latest retained session disposition for the claimant's current episode, with a decision reference. Claim text, evidence roots and witness histories stay with the authority. |

The controller invokes `refresh(key)` when a relevant result becomes available
or at a bounded freshness check. There is no worker or continuous poll. Stable
serving samples are coalesced until halfway through their lease. Other kinds
retain their source time and expiry, so repeating a source read does not renew
it. Serving expiry is at most two seconds and no later than an active M2
deadline. Candidate expiry is two seconds from publication, traffic uses its
existing window width, regional uses two configured publication intervals, and
M4 advisory expires after five seconds. All are clipped by the scoped lease.

Prepare the permitted keys and request a snapshot to initialize or recover.
An update gap or same-revision conflict hides cached records until a sufficiently
recent authoritative snapshot replaces the scope. Duplicates return before
payload processing. Old source evidence also has a per-key watermark. Expired
reads evict their record and return unavailable, and withdrawals remove entries.
Retained watermarks prevent old revisions from re-adding removed entries. The
grant caps each stream at 128 subject records and 32 regional records. Admission
uses closed, bounded fields and retains at most one last accepted envelope in
addition to latest records and watermarks. There is no pending queue.

The publication service and cache are opt-in in-process objects. Scope
capabilities and publisher identity checks rely on trusted Python callers.
They do not authenticate a remote component or establish evidence truth.
No route, socket or external listener exposes this interface. Stage 7E needs
transport framing, credential and revocation handling, cross-process time
semantics and end-to-end instrumentation. Stage 7F still needs native ownership
transfer and equivalent handover evidence. M1–M3 have no dependency on a
publisher, subscriber, resynchronization or an M4 result.

### Stage 7E loopback transport

The opt-in controller supervisor passes one endpoint of a connected IPv4
loopback TCP pair to each spawned RSU process. It retains the controller
endpoint. A connected pair provides reliable, ordered delivery and event-driven
reads with no persistent listening socket. HTTP would add request
or streaming conventions to this private connection. WebSockets would add
an upgrade and another framing layer. The TCP pair needs only the standard
library and runs independently of the standalone application.

Each worker is assigned one Stage 7D grant and a fresh 256-bit process-local
key through the spawn channel. HMAC-SHA-256 covers the frame length, sequence
and content with separate controller and RSU domains. Both sides demonstrate
key possession before data is sent. The receiver verifies scope, stream and
generation through shared Stage 7D admission, which also handles evidence
order, expiry, classification, duplicates and snapshot recovery. No secrets
appear in application payloads, command lines or measurement output. This
boundary assumes trusted OS process isolation and a trusted launcher. It
provides integrity and peer key possession on a private socket pair. Native
identity binding, encryption, deployment credential lifecycle and revocation
policy remain separate.

The optional sender owns a bounded FIFO of 16 pending messages and one
in-flight request. An oversized frame, failed authentication, frame deadline
or queue overflow invalidates the connection. The application can observe the
failure and the futures fail without an enforcement dependency. Recovery
after disconnection uses a new worker/key and a scoped snapshot. A publication
revision gap within a healthy connection withholds cache reads until a
snapshot. The receiver limits complete frame reads to five seconds after the
first byte. It can wait for that byte without polling. A frame is limited to
96 KiB, including a possible complete snapshot, and a routine update body to
768 bytes. Each frame has a 12-byte length/sequence header and 32-byte MAC.
Each publication request also has a 17-byte operation/clock header. Receipts
are separately authenticated and do not grant new policy authority.

The receiver keeps the simulator clock separate from measured wall intervals.
The controller sends its sampled logical time and host monotonic timestamp.
The receiver rejects clock samples delayed by more than 250 ms. It advances
freshness conservatively by elapsed wall time and withholds state after two
seconds without a fresh sample. The first frame after that silence requires
snapshot recovery. A scope withdrawal takes effect on receipt.
This bounded freshness window is not instantaneous cross-process revocation.
Stage 7F binds each new stream to the current controller ownership stamp.
Native 7F requires the qualified physical handover path.

All timings use Python `perf_counter_ns()` on the same Windows host. After
authentication, startup compares clock implementations and checks a signed worker timestamp lies
within the controller's send/receipt bracket. Record the bracket and reported
timer resolution. No clock is compared across hosts. Result readiness is
stamped after the shared simulator tick for the sampled publishing checkpoint,
with preparation timed separately per subject. Queue, serialization, send,
arrival, MAC verification, decode, admission and read timestamps establish
separate intervals. A successful admission makes authorized state readable
synchronously. The subsequent read and the controller's receipt time are
reported separately. The [benchmarks](../development/PERFORMANCE_BUDGET.md#stage-7e-loopback-publication)
describe Windows loopback and exclude physical network evidence.

## Mobility and handover

- **Identity.** Use an authorized enrollment/session binding for the first
  testbed. Keep the observed MAC/IP, modeled subject, infrastructure principal
  and physical identity distinct. Physical plausibility can flag continuity
  questions but cannot authorize inheritance. Without an eligible binding,
  apply the existing provisional identity semantics and explicitly record
  continuity as unavailable. Binding all aliases or identifying a human is
  outside the initial design.
- **Ownership.** Use controller-issued serving ownership per subject, epoch and
  generation. Separate association observed, ownership granted, rules applied,
  and authorized state readable. The target stages the remaining active policy
  state and confirms it against the new generation. The controller fences old
  writes and revokes old cache scope. Overlap supports scoped staging with a
  short expiry and no grant to publish before activation. Maintain a single
  authoritative reputation revision. OVS rules may overlap briefly as an explicit
  transition, subject to the safety and independent-budget contract.
- **Continuity and deadlines.** Carry applicable rule ownership and original
  deadlines, M2 detection/mitigation context required by the supported adapter,
  M3 current reputation/policy and required recovery state, and authorized
  evidence confidence as a separate optional field with its observation times.
  Stale evidence stays stale; handover does not reset penalties or refresh
  support. Test whether meter state can be transferred faithfully or requires
  an explicitly approved bounded reconciliation policy. The controller keeps
  the authoritative subject state to avoid copying raw history between RSUs.
- **Interruption.** If the old RSU disappears, reconcile from the controller's
  admitted state and mark unavailable information explicitly. If ownership or
  confirmation cannot be established, withhold remote state, report the
  incomplete handover and apply the documented local policy. Once the target
  is confirmed, resume from the authority's revision and remaining timers.
  Reject stale and conflicting source/target updates instead of choosing by
  receipt time. Test native association change and scoped policy continuity
  separately from simulated mobility.

### Stage 7F portable handover

Built-in mobility and SUMO through TraCI both feed `SimEngine._associate`.
The existing coverage rule and lane-model overlap hysteresis still choose the
modeled association. The authority is the engine. Its current ownership scope
is the logical subject, run generation, association epoch and RSU. The move
advances the epoch and commits the new RSU under the engine lock. A disconnect
has no RSU owner. A return to the same RSU gets a new epoch, and run reset
advances the generation. Previous ownership is invalidated at the same
modeled commit that updates the authoritative scope.

`HandoverController` is an optional trusted in-process interface. A current
stamp begins synchronization for a dedicated reader. It opens a Stage 7D
grant for that subject and target RSU with a two-simulated-second lease.
The default grant contains the serving summary. The caller may explicitly
request traffic, M4 or Stage 5 candidate summaries with their existing
classification and provenance. No scope is created in advance of association.
Pass a current ticket to `deliver_local` for the Stage 7D cache, or to `offer`
with an optional `LoopbackPublisher` bound to the same grant. `offer` enqueues
without waiting for network I/O. The caller owns the loopback worker lifetime.

| Portable transition | Evidence and behavior |
| --- | --- |
| Associated and fenced | The controller recognizes only the current subject/run/epoch/RSU stamp. Packets continue through existing engine enforcement immediately. |
| Waiting for intelligence | `begin` accepts the current stamp. A duplicate from the same reader and scope returns the same ticket. The controller retains at most one attempt per modeled subject with up to four summary keys. |
| Modeled completion | `poll` verifies the ticket, a readable unexpired cache admission or authenticated receipt, and agreement with the current serving summary. The engine projects the incoming telemetry, flood and safety policy under its lock. `Completion` records those policy probes and the modeled timing. |
| Stale, missing, expired, conflicting or unavailable | `poll` exposes the failure without changing forwarding. Retry with the still-current ticket and reader opens a new stream and fresh snapshot. A superseded ticket or late receipt cannot complete ownership synchronization. A reader that lost its process closes it before recovery. |

The in-process cache checks the live association. A loopback worker can retain
an earlier copy until withdrawal or its existing lease expires. The receipt
carries the read deadline on the shared monotonic clock, and the controller
still checks the live ownership stamp and simulated expiry before accepting
completion. Cache state and tickets convey no action rights. Modeled identity
is the existing network subject; physical similarity has no role in transferring
reputation or confidence. Cryptographic vehicle binding requires native evidence.

The same logical vehicle retains M2 detector state, independent meter buckets,
original mitigation deadlines, M3 reputation and confidence, and evidence
and scheduling state at the controller. Existing M1 ingress matching, M2
monitoring scope and safety exceptions determine which policies apply at the
target. The grant does not copy detector state, budgets, raw claims or histories.
The M4 fixture confirms one admitted claim and one observation through a move
and replay, and returns only the advisory disposition to the new cache.

Each transition records simulation time and `perf_counter_ns()` at trigger,
ownership transfer initiation and authoritative update. The latter is also
previous ownership invalidation. Coordination records sync initiation,
authorized availability, modeled policy readiness and final completion.
For remote availability, the receipt reports the receiver's admission time
on the Stage 7E same-host clock. Physical handover acceptance still requires
verified wireless association and deployed principals, previous- and
target-switch fencing and rule confirmation, meter and expiry continuity,
receiver observations and qualified clocks. [Stage 7F measurements](../development/PERFORMANCE_BUDGET.md#stage-7f-portable-handover)

## Failure resilience and security boundaries

| Failure | Expected behavior and recovery requirement |
| --- | --- |
| RSU loss or temporary disconnection | Other RSUs keep their own forwarding and authorized functions. The missing RSU's scope/leases expire. Reauthenticate and resynchronize against current owner generation on return. An incomplete transfer has its own observable status. |
| Controller unavailability | Installed, previously authorized OVS rules continue subject to their deadlines and the selected fail mode. Local components can enforce only the checks and gates they can perform with valid local state. A controller-resident M2 escalation, M3 transition or new ownership grant may be unavailable. Avoid default Ethernet fallback or indefinite retention of an expired rule. Require a reviewed per-traffic-class policy for unknown flows and planned outage behavior before native acceptance. On return compare ownership, rules, lifetimes and counters before declaring normal. |
| Delay, loss, duplicate or out-of-order publication | Keep M1–M3 enforcement free of waits on distribution, M4 and inference. Apply expiry locally. Existing acknowledged controls retain their lawful deadlines. Handle duplicates and gaps with scoped recovery as specified above. Report independent queue and transport failures. |
| Restart, stale or conflicting intelligence | Reconcile installed rules and authorized epoch before asserting readiness. Fence earlier writers and refuse conflicting records. Preserve active mitigation state with its remaining deadline where the authority can verify it. Report missing visibility and unsupported evidence to monitoring. |
| Cache or queue exhaustion | Reject or coalesce low-priority summaries with counters and explicit reasons. Reserve bounded capacity for required control events. Evict expired/unneeded scoped data first; eviction cannot create authority or silently relax an active policy. Request a bounded snapshot only when current necessary data cannot be recovered from admitted local state. |

Trust boundaries separate vehicle ingress, authorized RSU input, controller
policy authority, OVS management, local/dashboard readers and offline evidence
reviewers. Treat all incoming reports and parameters as untrusted until schema,
size, scope, role, epoch, freshness and rate checks pass. Separate OpenFlow
control credentials and the workload network from publication, telemetry and
dashboard access. Use authenticated integrity and access logging for service
messages. Record only minimum audit identifiers and decisions. A compromised
authorized component may fabricate observations within its own privileges.
Constrain damage with least privilege, bounded admission, detector/evidence
separation, revocation and independent evidence provenance. A compromised
controller is outside the fault tolerance of a single-controller deployment.
Controller outage drills test policy continuity, not resistance to controller
compromise. Separate logged identity, evidence roots, shared sources/conditions
and uncertainty. Hidden witness coordination can still yield apparently
independent evidence. Stage 6 supplied no cryptographic guarantee or basis
for promoting witness safeguards. [Stage 6 closure](../research/STAGE6_CLOSURE.md)

### Stage 7G portable recovery and reconciliation

`RSURecovery` is an optional controller-side supervisor for a fixed set of
serving subjects at one RSU. The caller supplies current Stage 7F ownership
stamps, then drives `service()` and `publish(subject)` from a single maintenance
task. Startup, transport waits, cleanup and retry delays take place outside
the engine lock and serving path. The supervisor creates no additional polling
thread. The default standalone application needs neither this supervisor nor
its loopback worker. Scope uses the existing Stage 7D limit of 128 subject
keys. Each session retains the latest receipt, per-subject freshness deadlines,
and at most 24 state transitions. Transport retains the existing 16-item queue.

| State | Entry and progression |
| --- | --- |
| Healthy | An authenticated snapshot has confirmed current scope, authorized readability and modeled policy. An ordinary admitted update renews its own subject's freshness. Duplicates and older revisions do not renew freshness. |
| Degraded | A gap, cache conflict, expiry or controller-side publication failure makes the supervisor withhold readiness. Retry with a fresh authoritative snapshot on the existing authenticated session when it remains usable. |
| Disconnected | Worker exit, disconnection, queue exhaustion or transport timeout withholds readiness. On retry, retire the worker and create a scoped grant, stream and private transport key. An authenticated connection alone is insufficient. |
| Reconciling | Verify the live controller scope and build the replacement snapshot from current engine state. Advance into resynchronization only with the complete granted serving scope. |
| Resynchronizing | Require a Stage 7D cache admission through Stage 7E. Verify all serving rows are readable, their leases are current, and the live authority still agrees with the snapshot and ownership stamps. Project target telemetry, flood and safety policy through the same probes as 7F. |
| Restored | The scope and modeled policy have been confirmed. Record receiver admission and final controller readiness separately. On the next admitted incremental update the session returns to healthy. |
| Rejected, exhausted or closed | Retire the session and withhold readiness. Stale ownership, local authentication failure and malformed, unauthorized or incompatible evidence do not trigger implicit retries. Repeated transient failures exhaust the attempt budget. |

The default allows three attempts per recovery episode with 100 ms initial
retry spacing, then 100 ms times the attempts used, and a 1.5 s bound per
configured transport wait. The maintenance task uses `retry_at_ns` to schedule
the next call. Idle worker exit is detected on the next health or service
check. The two-second replica freshness lease and original summary expiry
bound cached availability if a peer stops talking. Connection, admissions
and policy probes are separate. A `RecoveryReceipt` is historical. Check
`ready` before using it as a current availability signal.

The Stage 7D cache still validates scope, run generation, revision, evidence
provenance and expiry, and the private Stage 7E channel still checks each
frame's order and authentication. Warm repair uses the existing session.
Cold repair replaces both stream and private key. The controller rejects
obsolete ownership before publishing and after receipt, including an
acknowledgement that arrives after a handover. One stale subject revokes the
fixed scope, and a trusted caller can build a new scope from current owners.
Worker exit without a locally observed authentication error is exposed as
transport loss. The supervisor cannot infer the peer's reason for closing.

The run generation fences in-process resets. An opaque controller-incarnation
capability also distinguishes separate simulator instances that restart with
identical generation and epoch numbers. A restarted authority uses its fresh
run, ownership and publication streams. It has no durable mechanism for
restoring pre-crash mitigations, meter state, reputation or evidence from a
previous controller. Old caches have no action authority or recovery role.
The scope supervisor covers publication failure while the authority is alive.
Native switch fencing, controller reconnect and the per-traffic-class policy
for actual controller loss require isolated qualification and an approved
policy. The engine's serving rules, original deadlines, token budgets and
safety exceptions continue independently of publication failures. [Recovery measurements](../development/PERFORMANCE_BUDGET.md#stage-7g-portable-recovery)

### Stage 7H portable RSU placement

| Placement | Authority and isolation | Recommended use |
| --- | --- | --- |
| Shared process | Use the Stage 7D publisher and a separate `RSUIntelligenceCache` per RSU capability. All scopes and the authoritative engine share a process and its failure boundary. | Standalone and scaled simulation where the experiment does not require an inter-process boundary. Normal startup continues to run without optional publication workers. |
| Grouped worker | `RSUWorkerGroup` hosts up to eight authenticated loopback channels. Each channel has its own controller binding, grant, stream, key, cache, expiry, sequence and 16-entry outgoing queue. A channel can fail independently. A group process failure loses all its channels. | Scoped loopback experiments that can share the worker's failure and address-space boundary. Begin with one prestarted group with the default four channel slots. Allow space for a fresh handover binding. |
| Independent workers | Each session has its own process and the unchanged Stage 7E private loopback contract. Each restarted session gets a fresh key and stream. | Small isolation studies that need separate process failures. The three-worker memory fixture exceeds the proposed service budget. |

Trusted controller code starts and owns each optional group. The group can
receive a private socket and its grant over the supervisor's process pipe.
It opens no listening service. The existing authenticated `Channel` and Stage
7D admission checks still determine what can enter each cache. A full group
refuses a new binding and leaves its current channels in place. Scope expiry,
authority incarnation, ownership fencing and policy readiness still come from
the Stage 7F/7G contracts. `RSURecovery` can rebind inside a healthy group.
An owning maintenance task must replace a failed group and authorize fresh
sessions for its affected scopes. No worker issues serving policy or learns
another channel's state through the publication interface.

The explicit JSON encoder preserves the existing publication bytes, limits
and validation rules while avoiding recursive copying of typed records.
Cold measurements include interpreter bootstrap, imports and authenticated
connection establishment. Keep heavy controller imports behind a main guard
when launching bounded worker research on Windows. The slim benchmark entry
and prestarted groups have distinct startup, idle memory and failure costs.
[Stage 7H measurements](../development/PERFORMANCE_BUDGET.md#stage-7h-portable-scale-and-worker-placement)

### Stage 7I portable security boundary

The supported dashboard listener is `127.0.0.1`. Requests validate the host
and the browser context for the running port. In-process API mutations keep
the same controller authority and persist settings under the engine lock.
Request reads and response writes run outside that lock. A bounded listener
and body deadline limit concurrent HTTP resource use. The local app trusts
native clients on that host and provides no multi-user service boundary.

The private publication sender now checks its destination grant before
queueing a frame. Receiver-side MAC, directional sequence, scope and
revision validation remain independent, including during recovery. Grouped
workers maintain logical channel isolation within a trusted worker process.
Native least-privilege deployment, authenticated infrastructure identities,
controller-loss policy, and independent switch and receiver observations
require separate evidence. [Portable threat model and validation](../research/STAGE7I_PORTABLE_SECURITY.md)

### Stage 7J integrated acceptance

The supported Windows shared-process simulator passed portable acceptance.
Integrated traffic replay, scoped publication outages and grouped handovers
preserved packet outcomes under the tested workloads. Windows SUMO confirms
mobility, modeled handover and M4 continuity. It supplies no physical
switch, meter or radio observations. The release record lists the failed
cold and memory configurations, the supported 12-vehicle traffic scope,
research limits and separate prerequisites for native acceptance.
[Portable acceptance matrix](../development/STAGE7J_PORTABLE_ACCEPTANCE.md)

## Native Linux testbed recommendation

7B qualification is deferred. Keep the existing powered-off clone available
and apply the [execution checkpoint](../development/STAGE7B_TESTBED.md#execution-checkpoint)
when native qualification resumes. The native acceptance requirements below
still apply to the Linux testbed.

The Windows read-only inventory found System32 WSL with no installed distribution,
the VirtualBox executable, and SUMO 1.27.1 and `netconvert`. Mininet, OVS and Ryu
executables did not resolve on the inspected Windows PATH. An available executable
does not establish a provisioned VM or usable virtualization. Historical M2 notes
describe stale `mac80211_hwsim` and interface state after earlier runs. Use a fresh
guest snapshot and verify kernel and wireless readiness instead of assuming that a
working prior association will repeat. [Historical connectivity notes](../../research/baselines/Methodology2/CONNECTIVITY_FIX.md)

| Environment | Readiness decision |
| --- | --- |
| Dedicated Ubuntu 24.04 LTS guest | Preferred first candidate, based on the historical Ubuntu target and existing Windows hypervisor footprint. Verify virtualization, kernel modules and the complete user-space tuple before freezing it. Use a disposable guest with an isolated emulation segment. The project has yet to qualify a specific guest image or dependency combination. [Mininet-WiFi VM guidance](https://mininet-wifi.github.io/get-started/) |
| WSL2 | Consider only after verifying a provisioned distribution with compatible wireless simulation, OVS datapath, namespaces, kernel modules and isolation. Microsoft exposes custom kernels and modules through global WSL2 settings. Any relevant host-level change requires approval. [WSL configuration](https://learn.microsoft.com/en-us/windows/wsl/wsl-config) · [Mininet-WiFi kernel prerequisites](https://mininet-wifi.github.io/faq/) |
| Isolated Linux machine | Acceptable if already authorized and provisioned. Prefer it for repeat benchmark cohorts if VM scheduling or kernel constraints obscure results. Use a dedicated lab segment with no production or external workload targets. |

### Future 7B provisioning sequence

1. Obtain authorization for the guest/host, its resource budget, installation,
   privileged guest-only operations and the network boundary. A starting
   allocation is 4 vCPUs, 8 GiB RAM and a 40 GiB virtual disk for the first
   small topology. Keep management and workload segments separate, with no bridge
   to production interfaces and no workload egress. Allow dependency acquisition
   only through the approved setup path. Keep the Windows host, original repository
   and existing research evidence outside the writable guest workload scope.
2. Start from a checksummed Ubuntu image or already qualified guest. Record the
   distribution, image hash, kernel/config and installed module versions. Qualify
   network namespaces, Linux OVS datapath and `mac80211_hwsim`/wireless stack for
   the exact booted kernel. Approved guest setup would prepare those dependencies,
   Mininet-WiFi and its Mininet-compatible API, wireless tooling and OVS
   user/kernel components before the app. Verify negotiated OpenFlow 1.3 and
   meter behavior in the actual OVS datapath. [OVS OpenFlow support](https://docs.openvswitch.org/en/stable/topics/openflow/)
3. Pin the Mininet-WiFi revision and OVS package/datapath tuple after compatibility
   checks. Use an isolated Ryu environment with pinned Python, Ryu, eventlet and
   transitive dependencies; keep repository test Python at 3.10 or newer per
   `pyproject.toml`. Qualify Ryu imports, controller startup and the chosen OF1.3
   pipeline before relying on it. Ryu upstream reports it is unmaintained. Use it
   initially for isolated baseline parity. A maintained controller migration
   would be a separate architecture decision. Qualify the headless SUMO,
   `netconvert` and TraCI pair if required by the native mobility milestone.
   [Ryu upstream status](https://github.com/faucetsdn/ryu/blob/master/README.rst)
4. Run the [Stage 6 non-privileged preflight and bounded native checklist](../research/STAGE6_CLOSURE.md#native-linux-validation-checklist)
   inside the approved guest. Record Python imports, environment/package versions,
   logical ports, OVS datapath, radio/association capabilities, clock metadata and
   artifact hashes. Follow the [existing benchmark runbook](../../research/benchmarks/README.md#ubuntu-live-trial)
   for runner-owned topology startup and one baseline forwarding smoke. Confirm
   same-AP and cross-AP delivery on that image before attempting policy parity.
   Record failures with reasons. Use a new artifact directory for each repeat and
   a clean snapshot for recovery. In guest teardown clean up runner-owned state
   and retain independent controller, switch and receiver observations.

No image, package, network or host configuration was changed in Stage 7A.

## Provisional performance and resource budgets

Use the [recorded Stage 5/6 baselines](../development/PERFORMANCE_BUDGET.md) and
the [closure benchmark definitions](../research/STAGE6_CLOSURE.md#recorded-computational-benchmarks)
as context. Stage 5 representative tick p99 stayed below 7 ms and selected
dashboard payload increment was 945–1,366 JSON bytes. Stage 6 recorded 550.8 µs
p99 and 1,077,020 traced Python bytes at 128 modeled identities/12 scopes in a
separate scale proxy, and up to 391.2 µs in-process availability p99 in the
recurrence study. These are simulator/local observations on Windows. Native
transport, native Linux workload costs and production performance remain open.

The proposed pilot budget assumes one isolated 4-vCPU guest, one controller,
two RSUs and a small backbone, with a moderate reference workload of 12 modeled
subjects where the adapter supports it. Start native smoke on the existing
smaller topology. Progress to 32 authorized subjects per RSU and toward a
128-subject/12-scope process proxy in bounded increments. Make actual wireless
scale a separate approved cohort. Use identical workloads and offered traffic in
matched integration-enabled and baseline runs. At pilot scale, cap initial
benchmark attempts to three matched short runs, up to 3 minutes per run and
100 MiB of aggregate diagnostic artifacts per attempt. A limit hit produces an
incomplete measurement with a recorded reason before scaling. These limits are
engineering starting points and need native qualification.

| Metric | Provisional pilot target and measurement boundary |
| --- | --- |
| CPU and memory | Control/RSU services combined mean CPU at most one vCPU over the healthy pilot window, with at most 25% incremental process CPU in matched comparable controller runs enabling distribution. Report OVS, mobility and capture costs separately as well as total guest use. Cap incremental retained service memory at 32 MiB combined over the same warmed-up baseline. Measure per-process RSS/PSS where supported, Python allocations separately, and check repeated reconnect/expiry cycles for growth. |
| Evidence processing | p99 at most 1 ms from an admitted routine observation to immutable ready result with tracing disabled, leaving headroom over the archived local measurements. Report optional M4 computation and session time separately. |
| Native intelligence publication | Healthy p99 at most 50 ms from ready result to authorized remote availability for eligible, non-coalesced updates on the isolated management segment. Record observation-to-ready separately and report gap, drop, expiry and coalescing rates with denominators. Compare effective time through an actual authorized read. |
| Mitigation latency | p99 at most 100 ms from a committed enforceable decision to switch confirmation and separately to first receiver-observed changed treatment when the test probe cadence supports measurement. Record detector-window and onset-to-decision time independently. A switch barrier provides no evidence of receiver treatment. Use a declared probe cadence and clock resolution sufficient for the proposed bound; preserve censored/no-event cases. |
| Handover | Healthy p99 at most 250 ms from verified target association to both policy confirmation and authorized target availability. Report association readiness and the best/worst parts of the interval separately, preserve old-scope fencing and original mitigation deadlines. Count interrupted/unavailable cases separately with a deadline. |
| Communication and growth | Pilot envelope at most 768 encoded bytes per routine record, with up to 32 actively updated subjects per RSU and nominal one routine update per subject per second. Give policy/ownership events separate priority. Target mean 32 KiB/s wire traffic per RSU in healthy operation and a 64 KiB/s burst allowance over a 2 s recovery window, with measured connection and resync overhead in the denominator. Cap summary cache at 128 subject and 32 regional entries per RSU, 4 MiB accounted decoded cache/queue/replay state, and 256 outstanding publication entries. Count records, bytes, evictions and rejected inputs. |
| Recovery and scalability | Restore an authorized 32-subject scope within 2 s p99 after transport and authority become reachable on the pilot network. Record outage length separately and require expiry, no stale acceptance and bounded retries during outages. At larger proxy cohorts report per-subject update cost, fan-out, throughput, queues and tail latency; stop when any correctness or budget gate fails. |

Capture observation, decision, ready, enqueue, send, receive, accepted/read,
actuation and receiver timestamps with a common correlation identifier. Use
monotonic time within a clock domain and a calibrated mapping with uncertainty
across hosts. A one-way latency is unavailable when clock uncertainty prevents
resolving the target. Measure safety PDR, legitimate service, attack denial and
state continuity against the approved matched baseline. Preserve required safety
and policy invariants first. Freeze margins and offered workload after the
initial baseline, before judging candidate engineering performance. Report
sample counts with p50/p95/p99 and report sparse tails as descriptive. Separate
wall time from simulation time, modeled application bytes from wire bytes,
and host/guest measurements from local Python traces.
