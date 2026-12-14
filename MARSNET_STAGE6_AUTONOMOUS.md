# MarsNet 3.0 — Stage 6 autonomous research validation

## Authority and starting checkpoint
Work only in MarsVanet-Advanced. Read AGENTS.md, MARSNET_STAGE5_AUTONOMOUS.md,
the current mathematical specification, decision register, progress,
performance budget and handover. Inspect HEAD and the working tree with
read-only Git commands and preserve user changes. The reported Stage 5
baseline was 498 Python and 31 JavaScript tests, including 10 native SUMO
tests, four matching Stage 4F replay hashes, p99 update 121 microseconds and
dashboard increment 945–1366 bytes. These are historical measurements.

Follow the [current Git policy in AGENTS.md](AGENTS.md). The user exclusively
handles Git operations that modify repository state. Continue through
uncommitted work unless a genuine technical dependency requires a checkpoint.
At each validated milestone report the file inventory, commit inclusion and
exclusion guidance, and suggested commit message alongside results, blockers
and the next task. Stay within existing repository instructions and sandbox
restrictions. The original MarsVanet repository and host settings are out of
scope. Routine engineering and bounded experiments are authorized. Paid
services, deployment, substantial resource expenditure, destructive actions
and significant research-definition changes require approval.

## Research contract
Preserve all eight Stage 5 conflict decisions, existing legacy/adaptive baselines, independent M1–M3 protection, M4 eligibility, and separation of candidate scores from live enforcement. No ground truth in runtime inference, incident admission, identity linkage or mitigation. Ground truth is offline evaluation/training only. Do not claim simulation labels are independent real-world labels. Do not silently redefine Alpha, Beta, K, R0, evidence eligibility, regional inputs or objectives. Resolve definitions from approved records; document remaining ambiguity and continue unrelated work. Keep regional Beta fallback if definitions remain unresolved. Never manufacture fitted models, measurements or superiority claims. Publish relevant ready results promptly to authorized components, with version, scope, provenance, freshness and unavailable states; do not expose private histories. Preserve safety delivery and bound computational cost.

## 6A — Readiness and experiment protocol
Inventory actual implementations, existing alternatives, dataset schemas, label sources, scenarios, tests and environments. Identify gaps without repeating full Stage 5 audits. Record hypotheses, estimands, independent units, metrics, baselines, candidate selection criteria, resource limits and stop conditions before examining held-out results. Distinguish exploratory from confirmatory analysis. Verify what Stage 5 already measured and reuse reproducible results with provenance. Establish small smoke runs and measured baseline; derive provisional performance budgets, not arbitrary claims. Document missing definitions and blockers.

## 6B — Dataset and labels
Generate bounded reproducible simulated scenarios with varied seeds, traffic density, mobility, region, benign congestion, supported attack patterns, mixed behavior, intermittent connectivity and identity ambiguity. Use existing simulator and SUMO capabilities; keep experiments isolated from real networks. Record scenario truth separately from runtime observations, with label provenance, time alignment, uncertainty, coverage and incident deduplication. Distinguish attack labels from independently justified targets for Alpha/Beta/K: attack labels alone do not define optimal parameter values. Define parameter targets through documented offline objectives and constraints or leave fitting unavailable. Split by independent scenario/run/seed groups before preprocessing; hold out regions where feasible, prevent overlapping windows or duplicate entities leaking across partitions. Fit preprocessing only on training data. Preserve calibration and untouched final test sets. Report class balance, missingness, selection bias, exposure, label limitations and data hashes. Never invent real-world labels or use model predictions as independent truth.

## 6C — Regional intelligence and Beta
Recover exact approved input definitions, units, scope, observation quality and exposure from records. Test incident admission, deduplication, delayed bounded updates, missingness, publication freshness and regional handover. Use only eligible independent runtime evidence. If definitions remain open, document precise questions, retain deterministic fallback and proceed with unaffected work. Do not introduce external feeds or paid services without approval.

## 6D — Offline ML and calibration
Use existing RF and K pipeline; compare deterministic/simple baselines and candidate models. Define targets and safety-constrained objective before fitting. Tune on training/validation groups only; use bounded searches and early termination for unpromising configurations. Evaluate calibration where applicable, uncertainty, out-of-distribution behavior, abstention and fallback. Report model artifact hashes, feature order, preprocessing, versions, seeds and inference costs. If suitable targets/data are unavailable, leave fitted state unavailable and report why. No automatic deployment of trained artifacts.

## 6E — Conflict alternatives
Evaluate Stage 5 conflicts 1–3 and 5–8 using their approved alternative configurations, isolated offline or in paired simulation. Conflict 4 independent-evidence separation remains mandatory; ground truth may be an explicitly labeled offline oracle, never a deployable alternative. Use paired workloads and separate random streams, one-factor ablations followed by a small justified interaction study. Report effect sizes, uncertainty across independent runs, tradeoffs and negative results; avoid treating correlated packets as independent replicates. No exhaustive combinatorial sweep. If an alternative is not implemented, add a minimal isolated experimental implementation only when its definition is supported; otherwise record unavailable.

## 6F — Adaptive enforcement validation
Compare legacy, existing adaptive, Stage 5 shadow candidates and explicitly isolated simulation-only candidate enforcement. Preserve default live enforcement. Evaluate detection precision/recall, false mitigation, safety packet delivery, throughput, detection/mitigation delay, reputation/confidence trajectories, recovery, recurring mild violations, identity resets and verification cost. Test benign congestion, missing evidence, replay, handover and fallback. Do not equate confidence with innocence or claim cryptographic identity. Recommend promotion only if predeclared safety and efficacy criteria are met; actual live promotion requires user approval. If not met, retain shadow mode and report results.

## 6G — Scalability and result availability
Measure p50/p95/p99 update AND end-to-end publication latency, CPU, peak/retained memory, queue backlog, inference counts, network bytes, dashboard payload and safety metrics. Measure from eligible observation to computed result to authorized consumer availability, distinguishing compute, queue and transport delays. Test increasing vehicle/RSU counts and burst workloads within explicit local resource bounds. Reuse cached/incremental statistics, bounded queues and selective inference. Publish independently ready results without waiting for unrelated work. Record hardware, workload, sample counts, versions, seeds and measurement method. Compare with Stage 5 baseline under matched conditions; report regressions and limits. No unbounded sweeps; checkpoint experiments and resume rather than repeat completed runs.

## 6H — Native networking
Run available Linux/Mininet/OVS/Ryu and SUMO validation using existing supported environments and isolated virtual networks. Verify handover, meter behavior, safety and publication under native conditions. Do not install system components, alter host networking or bypass permission controls without approval. If environment unavailable, document exact missing prerequisite and reproducible commands; continue other work. Simulator results are not a substitute for native validation.

## 6I — Reproducible research package
Produce a concise research report, machine-readable metrics, experiment manifest, plots/tables, reproduction commands, data/model provenance and limitations. Separate engineering completion from research validation and live readiness. Update existing progress, decision register, mathematical specification, performance budget and handover; avoid duplicate documents. Include supported and unsupported hypotheses, held-out results, negative findings, skipped checks and remaining decisions. Regenerate Graphify only if available and useful without excessive cost. Run targeted tests throughout and broader regression at integration milestones. Preserve existing safety and replay baselines or explain any intentional isolated experiment differences. Provide final diff summary and suggested simple commit message; do not commit or push.

## Autonomous execution and reporting
Proceed 6A–6I without routine approval; adapt ordering to dependencies and continue independent tasks around blockers. Use small pilot runs before scaling, set explicit time/CPU/storage budgets based on local capacity, avoid unnecessary repeated audits and expensive inference. Keep progress files current with completed tasks, exact commands, results, artifacts, remaining tasks and blockers. Resume from checkpoints after session interruption. Stop for significant scientific decisions, unsafe/destructive changes, permissions, or substantial resource expenditure. Do not claim blocked tasks are complete. Final report must end with a short summary: completed stages, key measured results, unresolved blockers, live enforcement status, user action needed and next step. No Stage 7 implementation without approval.
