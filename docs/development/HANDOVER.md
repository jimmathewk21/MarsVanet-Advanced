# Stage 5 handover

Resume from [progress](PROGRESS.md) and the [development plan](IMPLEMENTATION_PLAN.md).
Reproduce the checkpoint fingerprints with `python -m scripts.check_replay`.
Keep fitted model availability, incomplete definitions, performance and
validation explicit. The user handles all Git operations that modify
repository state. Follow [AGENTS.md](../../AGENTS.md) for read-only inspection
and milestone reporting.

## Operate

Run `python main.py`, open **Stage 5 Trust Research**, and save **Calculate
experimental trust candidates** for the next run. **Reset** applies the choice.
The tab shares vehicle selection and the serial state poll. The Control Center
still selects legacy or adaptive enforcement. The Stage 3 observer and qualified
Stage 2 evidence can make regional Alpha eligible when independently supported
regional risk and an approved fitted artifact are also available. M4 can
populate separate targeted and audit counts and can supply evidence for an
explicit in-process adjudication. The ordinary app works with these options off.

Use the [offline workflow](../../learning/README.md#stage-5-feature-export-and-learning)
to export features, supply separate labels and validate optional models.
Repeated `--stage5-models FILE` options can load independently published
Alpha and Beta targets. The built-in component contract is
`SimEngine.stage5_component_result(requester_rsu, source)` for the
vehicle's current serving RSU. Trusted scoped publishers call
`submit_stage5_incident` or `submit_stage5_m4_incident` in process.
The local UI displays only the selected vehicle's current candidate.

## Reproduce

```powershell
python -m unittest tests.unit.test_stage5 tests.integration.test_http_api -q
$env:RUN_NATIVE_SUMO = '1'
python -m unittest discover -s tests -q
Remove-Item Env:RUN_NATIVE_SUMO
node --test tests/frontend/test_dashboard_ui.js
python -m scripts.check_replay
python -m scripts.benchmark_stage5
python -m scripts.benchmark_stage5 --memory --ticks 120
python -m research.experiments.stage5_ablations
```

Use the two historical methodology suites listed in the root README when
reproducing the full count. Native SUMO 1.27.1 and Chrome 158 were available
on Windows. Linux/Mininet validation was outside this run.

## Open research inputs

- Approve operational definitions and units for regional Beta's `A_r`, `O`,
  `P`, and `E` and specify adjudication coverage.
- Provide governed labels for bounded Alpha, corrective Beta residual and
  reference K, with independent groups across chronological partitions.
- Evaluate policy adoption, realistic sensor and identity provenance, larger
  workloads, disclosure and safety. Keep these Stage 6 questions separate.

No inferred truth or fitted weights are supplied. Graphify regeneration
requires Graphify on the project host.

## Stage 6

Exploratory research is conditionally closed at the verified `28f2a97`
checkpoint. Start with the [closure report](../research/STAGE6_CLOSURE.md)
for the serving configuration, archived evidence and reopening criteria.
Preserve legacy and deterministic adaptive enforcement, opt-in Stage 5 shadow
research, the regional fallback and opt-in live M4. No candidate qualified.
Keep calibration and final held-out allocations sealed and reuse archived runs.

The [native Linux checklist](../research/STAGE6_CLOSURE.md#native-linux-validation-checklist)
is ready for an authorized isolated testbed. Native publication also needs a
transport and correlated remote-read instrumentation. Independent recurrence,
service-demand, regional and witness evidence remain open for their respective
research or promotion decisions.

## Stage 7

Stage 7A architecture and readiness is complete. The verified input was `5c7bbea`
with Stage 6 conditional closure. Use the [architecture specification](../architecture/STAGE7_DISTRIBUTED_NETWORK.md)
and [7A–7J roadmap](STAGE7_ROADMAP.md) for component placement, current gaps,
native provisioning, budgets, acceptance gates and open decisions. Distributed
Network Integration and System Validation is the approved title. [Stage 7B
read-only preparation](STAGE7B_TESTBED.md) verified `cbff3ad`, identified the
Ubuntu 24 LTS source VM, and recorded the guest qualification sequence. The
native dependency tuple and baseline remain unqualified. Preserve serving
defaults, sealed data and the research record.

**Stage 7B execution.** The user provided guest authorization. The full clone
`MarsNet-Stage7-Testbed` is registered at `B:/MarsNet-Stage7-Testbed` with 4 vCPUs
and 4096 MiB RAM. All eight NICs are detached and shared folders, clipboard,
drag-and-drop and remote display are disabled. The source VM's configuration
hash and disk metadata matched before and after. Native qualification is
temporarily deferred. Keep the existing clone powered off and unchanged.
When native qualification resumes, apply the 6 GiB gate and guest preflight
in the [runbook](STAGE7B_TESTBED.md#execution-checkpoint).

**Windows standalone.** From the repository root, run `python main.py` with a
Windows Python interpreter version 3.10 or later. Use
`python main.py --no-browser --port 8765` to open the browser manually at
`http://127.0.0.1:8765`. The default built-in mobility backend serves the local
dashboard and APIs without Linux networking packages, a VM, WSL or Docker.
The tested interpreter was Windows CPython 3.12.7 UCRT. The executable must
resolve to an installed interpreter, including when Windows exposes a Store
alias. Optional native SUMO mobility uses a host installation with
`sumo`, `netconvert` and compatible TraCI. This procedure runs from source and
does not represent desktop packaging.

Verify the dashboard and API with `python -B -m unittest tests.integration.test_http_api -q`
and `node --test tests/frontend/test_dashboard_ui.js`. For the optional Windows
SUMO suite, set `RUN_NATIVE_SUMO=1` and run
`python -B -m unittest tests.native.test_sumo_native -q`. Confirm replay with
`python -B -m scripts.check_replay`.

The [7C enforcement boundary](../architecture/STAGE7_DISTRIBUTED_NETWORK.md#stage-7c-portable-enforcement-boundary)
shares policy evaluation between preview and the simulator. Keep OpenFlow
startup, switch handshakes, native meter and expiry behavior, receiver evidence
and native parity pending. Preserve serving behavior and Stage 6 restrictions.

**7D portable publication.** The [publication contract](../architecture/STAGE7_DISTRIBUTED_NETWORK.md#stage-7d-portable-publication)
is available through `open_rsu_publisher` for trusted components. Open a bounded
grant with a dedicated reader capability. Refresh permitted keys, take an
authoritative snapshot, and deliver record replacements or withdrawals to
`RSUIntelligenceCache`. On a gap, refresh and take a new snapshot. Cache reads
require explicit classification. No worker, polling endpoint or browser
control was added. Run `python -B -m unittest tests.unit.test_rsu_intelligence -q`
and `python -B -m scripts.benchmark_stage7d` for the portable contract and
local costs.

**7E loopback publication.** Use
`python -B -m unittest tests.unit.test_intelligence_transport tests.unit.test_rsu_intelligence -q`
and `python -B -m scripts.benchmark_stage7e`. `LoopbackPublisher` takes a
controller-issued grant and spawns one private loopback RSU worker. The optional
picklable consumer runs in the child after an authorized read. Submit a prepared
scoped snapshot during initialization, then complete incremental updates.
Check `submit` for a refusal and inspect the returned future for receipt or
transport failure. Use an authoritative snapshot after a reported gap. On
disconnect or queue exhaustion, close the worker and use a fresh worker/key
and snapshot under an authorized grant. Keep this facility outside normal
standalone startup. The [performance record](PERFORMANCE_BUDGET.md#stage-7e-loopback-publication)
contains the loopback results and process footprint.

**7F portable mobility and handover.** Use `HandoverController(engine)` from
trusted controller code. Call `ownership(subject)` after a mobility tick and
`begin(stamp, reader)` for an incoming scope. Use `deliver_local(ticket)` and
`poll(ticket)` for in-process availability and modeled policy readiness. For
an optional scoped process, use `grant(ticket)` to create a `LoopbackPublisher`,
pass it to `offer(ticket, link)` and poll without waiting on the packet path.
Keep that link open through completion and close it when finished. After a
failed sync on the current epoch, call `begin(stamp, reader, retry=ticket)`
and send a fresh snapshot. Check `is_current(stamp)` whenever interpreting
a historical completion against live ownership. The controller enforces
existing policy while synchronization is incomplete. Use the Stage 7D
publication contract for a subsequent ongoing subscription to that scope.

Reproduce with `python -B -m unittest tests.unit.test_handover tests.unit.test_intelligence_transport tests.unit.test_rsu_intelligence -q`,
`python -B -m scripts.benchmark_stage7f` and `python -B -m scripts.check_replay`.
For Windows SUMO, set `$env:RUN_NATIVE_SUMO='1'` and run
`python -B -m unittest tests.native.test_sumo_native -q`. Windows SUMO feeds
position and presence into modeled association. Native Linux qualification,
wireless association, enrolled identity and deployed controller/switch
fencing, independent meter/expiry continuity, receiver evidence and mapped
clocks remain pending. [Contract](../architecture/STAGE7_DISTRIBUTED_NETWORK.md#stage-7f-portable-handover) · [Measurements](PERFORMANCE_BUDGET.md#stage-7f-portable-handover)

**7G portable recovery.** From a trusted maintenance task, obtain current
`HandoverController.ownership(subject)` stamps for the intended RSU and pass
them as a tuple to `RSURecovery(engine, stamps)`. Use `service()` for initial
reconciliation and health checks, `publish(subject)` on a relevant change or
at a bounded freshness checkpoint, and `retry_at_ns` to schedule due recovery.
Check `ready` for a live scope. `last_receipt` records historical timing and
modeled policy. Release the session with `close()` or its context manager.
Keep this task outside the packet path. A stale scope or controller incarnation
requires a new explicit grant. Exhaustion and security rejection require a new
authorized session, and the previous replica supplies no authority state.

Run `python -B -m unittest tests.unit.test_rsu_recovery tests.unit.test_intelligence_transport tests.unit.test_rsu_intelligence tests.unit.test_handover -q`
and `python -B -m scripts.benchmark_stage7g`. The benchmark terminates only
the explicitly created benchmark workers. It measures warm snapshot repair,
cold authenticated recovery, two-RSU outages, and an injected persistent
startup failure. The tests also exercise a late handover acknowledgement,
old stream replay, cache conflict, queue exhaustion, expiry and a receipt
timeout. Preserve the distinction between publication failure with the
controller alive and loss of the enforcement controller. Cold controller
restart has no verified durable policy or evidence recovery. Actual switch
reconciliation and degraded-enforcement policy need native qualification
and explicit approval. [Recovery contract](../architecture/STAGE7_DISTRIBUTED_NETWORK.md#stage-7g-portable-recovery-and-reconciliation) · [Measurements](PERFORMANCE_BUDGET.md#stage-7g-portable-recovery)

**7H portable scale and placement.** The existing standalone simulator remains
the default. Use Stage 7D in-process caches for large simulation studies where
a client process is unnecessary. For scoped loopback studies, own the worker
with `with RSUWorkerGroup(capacity=4) as group`, then bind separately authorized
grants via `LoopbackPublisher(grant, group=group)` or use
`RSURecovery(engine, stamps, worker_group=group)`. Close individual channels
before retiring the group. Warm rebinding opens a new socket, key, grant and
cache. Group failure invalidates all hosted channels and requires a replacement
group and fresh synchronization. Use independent processes for explicit
process-level fault isolation and budget their memory before increasing scope.

Run `python -B -m unittest tests.unit.test_rsu_worker_group tests.unit.test_rsu_recovery tests.unit.test_intelligence_transport -q`
and `python -B -m scripts.benchmark_stage7h`. Use
`python -B -c "from scripts.benchmark_stage7h import main; main(['--timing-only'])"`
to reproduce the lightweight cold comparison, and `--checks-only` through
the same launcher for paired traffic, routine evidence, serialization and
memory. Keep heavy driver imports behind the launcher guard for cold-start
experiments. The recorded evidence distinguishes host bootstrap, warm socket
binding, and snapshot availability. [Placement contract](../architecture/STAGE7_DISTRIBUTED_NETWORK.md#stage-7h-portable-rsu-placement) · [Measurements](PERFORMANCE_BUDGET.md#stage-7h-portable-scale-and-worker-placement)

**7I portable security.** The dashboard accepts direct IPv4 loopback binds
and validates local browser request context. The HTTP resource bounds keep
request reads and response writes outside the engine lock. A publisher checks
its destination grant before queueing and serialization. Keep the receiving
cache's authenticated and scoped admission checks, and replace the session
key and stream after disconnection. A grouped worker is a shared trust and
failure boundary. Use independent workers only where the study needs separate
process failure domains. [Threat model and test matrix](../research/STAGE7I_PORTABLE_SECURITY.md)

Run `python -B -m unittest discover -v`, `node --test tests/frontend/test_dashboard_ui.js`,
`python -B -m scripts.check_replay`, and
`python -B -c "from scripts.benchmark_stage7i import main; main()"`. Set
`$env:RUN_NATIVE_SUMO='1'` for installed Windows SUMO. The smoke test launches
the real Windows server with optional worker and native networking modules
blocked. Keep native
actuation, deployed credentials, physical timing and actual controller-loss
enforcement open until independently qualified. [Overhead record](PERFORMANCE_BUDGET.md#stage-7i-portable-security-overhead)

**7J portable release acceptance.** Start with the [acceptance report](STAGE7J_PORTABLE_ACCEPTANCE.md)
for the supported Windows configuration, requirements matrix, performance
limits and the native remainder. For a quick integrated rerun, use
`python -B -c "from scripts.evaluate_stage7j import main; main()"`. The
report supplies the remaining workload and test commands with expected
replay and serving results. The default source startup needs only Python.
The live visual observation is inconclusive. The VM and physical network
acceptance remain pending. Resume any further development after direction
and apply the existing native resource and isolation gates when relevant.
