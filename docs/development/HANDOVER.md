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

Resume from the [Stage 6 protocol and results](../research/STAGE6_PROTOCOL.md).
The first reproducible pilot is available. Confirmatory fitting, held-out
evaluation, native networking and live promotion have separate prerequisites.
Continue through uncommitted work. At each validated milestone give the
user the file inventory, commit boundaries and suggested commit message.

The joint follow-up is complete for its exploratory budget. Before unsealing
held-out workloads, establish independent regional adjudication and evidence
coverage and a supported candidate that improves the predeclared control
objective. Continue to use the documented fallback for regional Beta.
An isolated Linux testbed is still needed for Mininet-WiFi, OVS, and Ryu.

The [causal diagnostic](../research/STAGE6_CAUSAL.md) explains the tie.
Preserve the longer recovery window and owner-specific packet counters.
Do not expand the parameter grid or open held-out data without independent
regional inputs and a measurable candidate advantage.

The [targeted recovery follow-up](../research/STAGE6_CAUSAL.md#targeted-recovery-window-follow-up)
now measures the candidate release differences beyond the prior cutoff.
Other parameter combinations and confirmation runs remain outside this
bounded follow-up. A delivery-benefit test needs independently justified
legitimate service demand during recovery.

Resume from the [threshold and M4 report](../research/STAGE6_THRESHOLDS_M4.md).
Preserve the no-worse-denial gate and benchmark the tradeoff between
over-restriction and recurring denial on independently justified workloads.
Correlated witness validation needs evidence of shared causes across
installations. The existing local fixtures supply adverse controls and
do not supply field evidence or eligible training targets.

The [recurrence and dependency milestone](../research/STAGE6_RECURRENCE_DEPENDENCY.md)
closes the bounded candidate tests. Further evaluation needs independently
validated post-incident service demand and trustworthy observation-domain
provenance. Keep held-out data unopened until a candidate qualifies.
