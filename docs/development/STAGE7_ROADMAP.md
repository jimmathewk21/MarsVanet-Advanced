# Stage 7 autonomous implementation roadmap

**Stage 7A complete.** The approved Stage 7 title is *Distributed Network
Integration and System Validation*. The [architecture](../architecture/STAGE7_DISTRIBUTED_NETWORK.md)
records the proposed placement, serving invariants, exchange and handover
contracts, Linux readiness and provisional engineering budgets. The input
checkpoint is `5c7bbea` on `main`, the direct successor of `28f2a97`. Its tree
was clean and its local `origin/main` reference matched. The authorized Stage
7B [full clone is provisioned](STAGE7B_TESTBED.md#execution-checkpoint). Native
qualification is temporarily deferred and incomplete. The clone stays powered
off and untouched while qualification is deferred. Normal MarsNet operation
remains standalone on Windows, with no dependency on a VM, WSL, Docker, or a
remote controller. Portable 7C–7G are complete. Native enforcement parity,
native RSU identity binding and 7H–7J remain separate milestones.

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
| **7D · Distributed RSU intelligence** | 7A contract plus approved service identity/scope model before native exposure. Implement versioned scoped snapshots and updates, bounded caches and explicit validity and authorization controls. The 7D implementation uses an in-process publication seam. 7B and 7C remain prerequisites for integration with actual native associations and policy results. | Schema and authorization contract, resync, and portable tests for scope validation, stale/reordered/duplicate input, boundedness, loss and snapshot repair. Native identity and scope binding remain separate checks. | Coalesce superseded summaries and avoid global fan-out. Network credentials, listening exposure and deployed trust policy require approval. No native exposure with unresolved authority or scope semantics. |
| **7E · End-to-end result availability** | 7D for local instrumentation, 7B–7D for network measurement. Instrument observation, ready, queue, send, receive and authorized read, and correlate rule and receiver observations. Extend bounded monitoring and artifact summaries where needed. | Split simulator, local multiprocess and native results. Report measured native p50/p95/p99 and cost with clock quality, losses and denominators. Confirm true authorized remote availability in a declared healthy workload and meet the frozen budget. | Reuse shared spans and sample expensive metrics. Instrumentation can be implemented and tested on localhost after authorization. Native claims remain blocked without transport, time correlation or sufficiently resolved clocks. |
| **7F · Mobility and handover** | 7C and 7D for native enforcement/ownership, 7E instrumentation. Add association binding, fencing and scoped transfer with retained mitigation deadlines. Reuse simulator and SUMO coverage for early contracts, with native association evidence for acceptance. | Handover state-transition tests, including overlap, stale source, alias, lost old RSU and interrupted transfer. Demonstrate target rule confirmation, current authorized state, old scope expiry and receiver continuity against a matched baseline. | Transfer minimum state and bound pending grants. Need approved identity/ownership and native scope decisions. If meter handover cannot preserve semantics or identity/clock evidence is insufficient, keep acceptance open. |
| **7G · Failure resilience** | 7C–7F for integrated acceptance. Add bounded retry, resync and controller/switch reconciliation with reviewed fail-mode and policy lifetimes. Use controlled local fault fixtures and authorized guest tests. | Recovery matrix with local and isolated native evidence for delay, loss, duplicates, cache saturation, partitions, RSU/controller restart and conflict. Confirm safety invariants, no silent policy relaxation, deadline-bounded recovery and explicit unavailable states. | Use deterministic fault schedules and stop at first unsafe result. Local failure work can precede Linux. Live disruption needs approved isolated guest authority. An unapproved degraded policy or stale-control acceptance blocks progression. |
| **7H · Scalability and optimization** | Healthy measurements from 7E and correctness/failure gates from 7G for native scale. Progress from the small native baseline through bounded proxy cohorts. Optimize proven hotspots in caches, update selection, instrumentation or storage. | Matched workload report with CPU, memory, latency, wire overhead, queue depths, safety and correctness at each supported size. Rerun targeted contracts on changed paths. Stop expansion when limits or correctness gates fail. | Host capacity, cost and repeated run ceilings must be frozen before scaling. Process proxies can run independently of Linux after authorization. Larger native or production-scale use requires explicit scope and resource approval. |
| **7I · Security validation** | 7C–7H for the integrated surface. Verify authorization, rule separation, integrity, stale/replayed/invalid record rejection, evidence isolation and documented degraded behavior. Maintain a least-privilege configuration and credential lifecycle record. | Threat-to-control traceability, negative-access fixtures, configuration checks and isolated tests for known failure modes. Verify unauthorized inputs cannot publish or actuate, evidence integrity gates hold, and hidden coordination limitations remain explicit. | Use bounded synthetic fixtures and already authorized lab scope. No tests against external systems. Missing transport authorization, unmitigated violations of serving invariants or unjustified security claims block release. |
| **7J · Final system evaluation** | Accepted native 7B–7I deliverables plus a frozen evaluation and measurement plan. Run agreed matched baseline cases covering forwarding, handover, results and resilience with existing safety/efficacy gates. | Reproducible reports with config and hashes, run-level data, regression outcomes, limits and open decisions. Final acceptance needs native evidence for its claims, documentation and no regression of required serving invariants. | Reuse evidence where workloads match and keep evaluation bounded. Agree the final resource envelope and sign-off. No live promotion, production deployment, ML or sealed Stage 6 use is implied. Missing native acceptance stays open. |

## Platform gates and revised execution order

The Windows column identifies work whose own acceptance can be completed on
Windows. The middle column identifies work that can start on Windows and
remains open until the corresponding native acceptance. The last column covers
work that needs the authorized native Linux networking environment.

| Stage | Complete and validate on Windows | Prepare on Windows, accept with native evidence | Native Linux networking required |
| --- | --- | --- | --- |
| 7C | Standalone launch, built-in mobility, pure policy decisions, precedence, deadlines and simulator regression. Exercise observation and action contracts with deterministic fixtures. | Build and test Ryu-facing mappings for rule ownership, acknowledgements and unsupported actions. | Verify actual OpenFlow 1.3 negotiation, DPIDs/ofports, M1 precedence, independent meter and burst behavior, M2 expiry, M3 recovery and receiver-observed enforcement and safety. |
| 7D | Versioned scoped snapshots, authorization with fixture principals, bounded cache and ordering, expiry, replay rejection and reconnect/resync. Portable tests use in-process publication. | Keep fixture identities separate from actual association and service identities. Prepare authenticated envelopes and integration for approved identity/scope bindings. | Verify bindings to actual RSU associations, native policy results and the isolated management network. |
| 7E | Instrument observation, decision, ready, queue, send, receive and authorized read. Verify correlation, clock handling and local timing in Windows processes. | Prepare trace collection and clock-quality checks for the integrated result and receiver path. | Measure actual remote authorized availability and native decision-to-switch and decision-to-receiver latency under the approved topology and workload. |
| 7F | Test ownership generations, stale-state rejection, alias handling, retention of mitigation deadlines and interrupted handovers with modeled mobility. Windows SUMO is an optional mobility check. | Implement scoped transfer and real association/actuation boundaries using fixtures. | Verify wireless association changes, target-rule and meter continuity, old scope fencing and receiver behavior during actual handover. |
| 7G | Portable publication gap, conflict, queue exhaustion, timeout, worker crash, scope revocation and restart fencing are validated with bounded fixtures. | Qualify switch reconciliation with a double after reviewing the degraded-enforcement contract. | Verify outage behavior of installed OVS rules, switch/controller reconnect and safety and delivery during native recovery. |
| 7H | Measure bounded process proxies for cache growth, CPU, memory, queue depths and loopback latency. Optimize portable bottlenecks against matched Windows baselines. | Prepare load profiles and instrumentation for the approved lab budgets. | Measure supported native scale, wire overhead, packet outcomes and resource limits on the qualified topology. |
| 7I | Validate access boundaries, stale/replayed/invalid records, integrity handling, least privilege with fixture identities and offline-evidence separation. | Prepare credential lifecycle and configuration checks for deployed identities and network boundaries. | Validate native isolation, approved credentials and scopes, unauthorized actuation prevention and degraded behavior in the integrated lab. |
| 7J | Produce a standalone Windows acceptance record covering normal operation, serving regressions, local budgets and scoped evidence. | Freeze the integrated evaluation protocol, matched baselines, metrics, manifests and reproduction steps. | Complete integrated native evaluation. Final Stage 7 system acceptance still requires applicable native 7B–7I evidence. |

1. **Next, 7C portable enforcement boundary.** With implementation authorization,
   establish the Windows standalone acceptance baseline and the smallest shared
   observation, decision and action boundary that preserves current serving
   behavior. Validate it through the normal Windows app and bounded adapter
   fixtures.
2. **Advance portable work by dependency.** Follow with 7D scoped publication
   and 7E local instrumentation. Build the 7F ownership and handover contracts
   and 7G recovery on those seams. Run targeted 7I security checks throughout.
   Run 7H Windows resource proxies after portable timing and recovery checks
   are stable, then assemble the 7J Windows acceptance record.
3. **Resume the native path separately when directed and the host gate passes.**
   Qualify 7B, then verify 7C enforcement and 7D native binding. Measure 7E remote
   availability and 7F handover before validating 7G outage recovery. Complete
   7H and 7I native gates before 7J integrated acceptance. Track portable and
   native acceptance independently.

Retain the [approved budget framework](../architecture/STAGE7_DISTRIBUTED_NETWORK.md#provisional-performance-and-resource-budgets)
and its measurement definitions. Keep Windows-process and native-network results
separate, including timing boundaries and workload provenance. A Windows proxy
cannot establish radio, switch, receiver or remote-RSU timing in the integrated
native topology.

## Open decisions and approvals

| Decision | Resolve before |
| --- | --- |
| Resume deferred qualification of the approved clone when directed and after verifying the host memory gate. The exact Mininet-WiFi/kernel, OVS and Ryu/Python/eventlet tuple still needs qualification. | Native 7B validation. Host changes require separate explicit approval. |
| Agree the first native traffic classes and equivalence tests for independent meters, timers, forwarding exceptions and unsupported actions. Select switch fail mode and accepted degraded policy for each traffic class. | 7C native parity and 7G outage acceptance. Any serving contract change needs explicit approval. |
| Assign policy owner and scoped identities, the credential issuer and trust root, rotation/revocation policy, initial transport boundaries, and retention/access rules for subject results. | 7D native exposure and 7I sign-off. Portable contract work can use fixture identities. |
| Approve subject binding and serving ownership on the target, overlap/revocation deadline, and behavior when valid state or meter continuity cannot be transferred. | 7F native handover. Physical similarity can remain research context only. |
| Qualify clock uncertainty, select measurement workload and matched native baseline, then freeze resource and acceptance limits. Approve substantial scale or resource changes. | 7E native latency claims and 7H/7J evaluation. Measured native evidence may revise provisional targets before comparative acceptance. |
| Consider a maintained controller substitute, multi-controller availability, non-lab exposure, or external data only if separately justified and authorized. | Any broader work. The first isolated baseline uses the existing Ryu adapters. |

## Remaining effort and resume point

Planning estimate in focused engineering days, excluding
waiting for approvals, failed dependency combinations, field evidence and
production hardening. Substages may overlap; the row sum is engineering effort.

| Stage | Days | Main uncertainty |
| --- | ---: | --- |
| 7B | 1–2 | Guest, kernel/wireless and Ryu package compatibility |
| 7C native remainder | 2–4 | OpenFlow match, independent meter and timeout equivalence |
| 7D integration remainder | 2–4 | Native scope binding, credential and transport integration |
| 7E native remainder | 1–2 | Cross-host clock quality, network correlation and native instrumentation cost |
| 7F native remainder | 2–4 | Wireless association evidence, switch fencing and target-rule and meter continuity |
| 7G native remainder | 1–3 | Review controller-loss policy and qualify deployed switch reconciliation |
| 7H | 2–4 | Capacity envelope, workload limits and bottlenecks |
| 7I | 2–3 | Authorization and evidence-boundary validation |
| 7J | 2–3 | Matched runs, regression and final evidence packaging |
| **Remaining estimate** | **15–29** | Planning estimate after portable 7G. Reassess after native 7B qualification. |

Next, once authorized, start 7H with the recorded [7G recovery baseline](PERFORMANCE_BUDGET.md#stage-7g-portable-recovery).
Compare shared-process, grouped-worker and independent-process RSUs with a
matched scoped workload and equivalent authorization and failure isolation.
The three 7E workers totaled approximately 92 MiB in Windows working sets;
combined whole-process compliance is still open. The 7F cold handover took
650.229 ms p99 against 250 ms. Separate process bootstrap and authentication
from snapshot processing, and keep end-to-end deadlines in the comparison.
Authenticate deployed principals and define cross-host clock and expiry handling
before native exposure. The
[7B host-memory gate](STAGE7B_TESTBED.md#execution-checkpoint) applies when native
qualification resumes.
Stage 6 stays conditionally closed. Its research, candidate promotion and
held-out gates remain independently governed by the [closure report](../research/STAGE6_CLOSURE.md).
