# Stage 7 autonomous implementation roadmap

**Stage 7A complete.** The approved Stage 7 title is *Distributed Network
Integration and System Validation*. The [architecture](../architecture/STAGE7_DISTRIBUTED_NETWORK.md)
records the proposed placement, serving invariants, exchange and handover
contracts, Linux readiness and provisional engineering budgets. The input
checkpoint is `5c7bbea` on `main`, the direct successor of `28f2a97`. Its tree
was clean and its local `origin/main` reference matched. The authorized Stage
7B [full clone is provisioned](STAGE7B_TESTBED.md#execution-checkpoint). Its boot
and native qualification are pending at the host memory gate. Stage 7C–7J
implementation has not begun. This roadmap grants no installation, privileged,
remote or Git write permissions. Start later implementation only when directed
by the user.

## Milestones and gates

All native work assumes a separately authorized, isolated lab. Each implementation
milestone ends by updating [progress](PROGRESS.md), [handover](HANDOVER.md) and
applicable decisions with source fingerprints, exact commands, workload and
environment, measured thresholds, failed or skipped checks and recommended
commit contents. Apply [the project Git policy](../../AGENTS.md) throughout.

| Stage and objective | Dependencies, scope and expected changes | Deliverable, tests and acceptance | Resource and authorization gate |
| --- | --- | --- | --- |
| **7A · Architecture and readiness** | Verify Stage 6 closure, inspect existing simulator/native contracts and environment, compare placements, specify alternatives, acceptance and work order. Documentation only. | Architecture, this roadmap, open decisions and handover. Verify repository paths, status, links and source descriptions. Preserve sealed data and serving defaults. | Read-only inspection and targeted checks. No provisioning or Stage 7B–7J implementation in 7A. |
| **7B · Native Linux testbed** | 7A and an approved environment. Qualify an image and exact kernel, wireless, Mininet-WiFi, OVS, Ryu/eventlet and app Python tuple. Validate SUMO/TraCI if part of the guest manifest. Add a reproducible guest manifest and preflight procedure. | Versioned and checksummed image/dependency manifest, isolated preflight and baseline smoke evidence. Verify guest compatibility, same- and cross-AP forwarding, DPIDs, ports, OF1.3 and a small repeatable topology with owned cleanup. | Begin with one bounded exercise and a fresh artifact directory. Need authorization for VM/host, install, isolation, resources and guest privilege. No progression to native tests if isolation, wireless capability, OF negotiation or baseline smoke fails. |
| **7C · Native enforcement integration** | 7B for native acceptance. Implement thin native observation and actuation adapters using existing M1–M3 contract and baseline code. Start with the supported topology and traffic classes. Keep controller-owned rules/cookies and correlate confirmation, counters and receiver evidence. | Diffs and a parity matrix with pure policy tests, mocked adapter tests and native smoke. Confirm precedence, applicable independent meter behavior/bursts, M2 step and expiry, M3 tier/recovery and safety forwarding against the frozen supported contract. | Reuse pure helpers and bounded statistics. Native execution needs approved guest scope. Any necessary observable policy difference or new controller framework requires approval before treating it as parity. Unresolved port, counter or semantics gaps block native acceptance. |
| **7D · Distributed RSU intelligence** | 7A contract plus approved service identity/scope model before native exposure. Implement versioned scoped snapshots and updates, bounded caches, explicit validity and authorization/exposure controls. Supply test transports. 7B and 7C are required only for integration with actual native associations and policy results. | Schema and authorization matrix, resync contract, unit and two-process loopback tests for scope/role validation, stale/reordered/duplicate input, boundedness, loss and snapshot repair. Native identity and scope binding remains an explicit separate check. | Coalesce superseded summaries and avoid global fan-out. Pure/fake and localhost work can proceed after authorization independently of Linux; network credentials, listening exposure and deployed trust policy require approval. No native exposure with unresolved authority or scope semantics. |
| **7E · End-to-end result availability** | 7D for local instrumentation, 7B–7D for network measurement. Instrument observation, ready, queue, send, receive and authorized read, and correlate rule and receiver observations. Extend bounded monitoring and artifact summaries where needed. | Split simulator, local multiprocess and native results. Report measured native p50/p95/p99 and cost with clock quality, losses and denominators. Confirm true authorized remote availability in a declared healthy workload and meet the frozen budget. | Reuse shared spans and sample expensive metrics. Instrumentation can be implemented and tested on localhost after authorization. Native claims remain blocked without transport, time correlation or sufficiently resolved clocks. |
| **7F · Mobility and handover** | 7C and 7D for native enforcement/ownership, 7E instrumentation. Add association binding, fencing and scoped transfer with retained mitigation deadlines. Reuse simulator and SUMO coverage for early contracts, with native association evidence for acceptance. | Handover state-transition tests, including overlap, stale source, alias, lost old RSU and interrupted transfer. Demonstrate target rule confirmation, current authorized state, old scope expiry and receiver continuity against a matched baseline. | Transfer minimum state and bound pending grants. Need approved identity/ownership and native scope decisions. If meter handover cannot preserve semantics or identity/clock evidence is insufficient, keep acceptance open. |
| **7G · Failure resilience** | 7C–7F for integrated acceptance. Add bounded retry, resync and controller/switch reconciliation with reviewed fail-mode and policy lifetimes. Use controlled local fault fixtures and authorized guest tests. | Recovery matrix with local and isolated native evidence for delay, loss, duplicates, cache saturation, partitions, RSU/controller restart and conflict. Confirm safety invariants, no silent policy relaxation, deadline-bounded recovery and explicit unavailable states. | Use deterministic fault schedules and stop at first unsafe result. Local failure work can precede Linux. Live disruption needs approved isolated guest authority. An unapproved degraded policy or stale-control acceptance blocks progression. |
| **7H · Scalability and optimization** | Healthy measurements from 7E and correctness/failure gates from 7G for native scale. Progress from the small native baseline through bounded proxy cohorts. Optimize proven hotspots in caches, update selection, instrumentation or storage. | Matched workload report with CPU, memory, latency, wire overhead, queue depths, safety and correctness at each supported size. Rerun targeted contracts on changed paths. Stop expansion when limits or correctness gates fail. | Host capacity, cost and repeated run ceilings must be frozen before scaling. Process proxies can run independently of Linux after authorization. Larger native or production-scale use requires explicit scope and resource approval. |
| **7I · Security validation** | 7C–7H for the integrated surface. Verify authorization, rule separation, integrity, stale/replayed/invalid record rejection, evidence isolation and documented degraded behavior. Maintain a least-privilege configuration and credential lifecycle record. | Threat-to-control traceability, negative-access fixtures, configuration checks and isolated tests for known failure modes. Verify unauthorized inputs cannot publish or actuate, evidence integrity gates hold, and hidden coordination limitations remain explicit. | Use bounded synthetic fixtures and already authorized lab scope. No tests against external systems. Missing transport authorization, unmitigated violations of serving invariants or unjustified security claims block release. |
| **7J · Final system evaluation** | Accepted native 7B–7I deliverables plus a frozen evaluation and measurement plan. Run agreed matched baseline cases covering forwarding, handover, results and resilience with existing safety/efficacy gates. | Reproducible reports with config and hashes, run-level data, regression outcomes, limits and open decisions. Final acceptance needs native evidence for its claims, documentation and no regression of required serving invariants. | Reuse evidence where workloads match and keep evaluation bounded. Agree the final resource envelope and sign-off. No live promotion, production deployment, ML or sealed Stage 6 use is implied. Missing native acceptance stays open. |

**Dependency order.** The native path is `7B → 7C → 7D/7E native integration →
7F → 7G → 7H/7I → 7J`. After separate authorization, portable policy seams and
tests for 7C, schema, cache and authorization fixtures for 7D, local timing for
7E, ownership and resync state-machine cases for 7F/7G, proxy scale for 7H and
negative-access checks for 7I can run without Linux when their immediate
dependencies are satisfied. Native readiness and remote availability claims
still require the qualified lab. Implement independent work when permitted and
record anything blocked, rather than repeating completed Stage 6 studies.

## Open decisions and approvals

| Decision | Resolve before |
| --- | --- |
| Approve guest or isolated host, privilege and network boundary, installation, and resource allocation. Exact compatible Mininet-WiFi/kernel, OVS and Ryu/Python/eventlet tuple is still to be qualified. | Provisioning or privileged guest validation in 7B. Host changes require separate explicit approval. |
| Agree the first native traffic classes and equivalence tests for independent meters, timers, forwarding exceptions and unsupported actions. Select switch fail mode and accepted degraded policy for each traffic class. | 7C native parity and 7G outage acceptance. Any serving contract change needs explicit approval. |
| Assign policy owner and scoped identities, the credential issuer and trust root, rotation/revocation policy, initial transport boundaries, and retention/access rules for subject results. | 7D native exposure and 7I sign-off. Portable contract work can use fixture identities. |
| Approve subject binding and serving ownership on the target, overlap/revocation deadline, and behavior when valid state or meter continuity cannot be transferred. | 7F native handover. Physical similarity can remain research context only. |
| Qualify clock uncertainty, select measurement workload and matched native baseline, then freeze resource and acceptance limits. Approve substantial scale or resource changes. | 7E native latency claims and 7H/7J evaluation. Measured native evidence may revise provisional targets before comparative acceptance. |
| Consider a maintained controller substitute, multi-controller availability, non-lab exposure, or external data only if separately justified and authorized. | Any broader work. The first isolated baseline uses the existing Ryu adapters. |

## Remaining effort and resume point

Planning estimate in focused engineering days after testbed access, excluding
waiting for approvals, failed dependency combinations, field evidence and
production hardening. Substages may overlap; the row sum is engineering effort.

| Stage | Days | Main uncertainty |
| --- | ---: | --- |
| 7B | 1–2 | Guest, kernel/wireless and Ryu package compatibility |
| 7C | 3–5 | OpenFlow match, independent meter and timeout equivalence |
| 7D | 3–5 | Scoped transport, credential and cache/recovery semantics |
| 7E | 2–3 | Correlation, clock quality and instrumentation cost |
| 7F | 3–5 | Native association, state fencing and meter continuity |
| 7G | 2–4 | Degraded policy and restart/reconciliation behavior |
| 7H | 2–4 | Capacity envelope, workload limits and bottlenecks |
| 7I | 2–3 | Authorization and evidence-boundary validation |
| 7J | 2–3 | Matched runs, regression and final evidence packaging |
| **Total** | **20–34** | Scope and estimates should be refined after 7B and 7C. |

Next, recheck the [7B host-memory gate](STAGE7B_TESTBED.md#execution-checkpoint),
then boot only the existing authorized clone and run the guest preflight before
native smoke.
Stage 6 stays conditionally closed. Its research, candidate promotion and
held-out gates remain independently governed by the [closure report](../research/STAGE6_CLOSURE.md).
