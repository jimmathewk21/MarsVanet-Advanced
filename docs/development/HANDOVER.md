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
hash and disk metadata matched before and after. The latest boot gate failed
with 1.64 GiB available. Recheck the 6 GiB gate, boot only the clone once it
passes, and resume at guest inventory in the [runbook](STAGE7B_TESTBED.md#execution-checkpoint).
No additional VM or Stage 7C implementation has been authorized.
