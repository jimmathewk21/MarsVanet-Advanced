# MarsNet 3.0 — autonomous Stage 5 development mandate

## Authority and execution
The current [Git policy in AGENTS.md](AGENTS.md) governs all repository
operations and milestone reporting. The user exclusively performs Git
operations that change repository state. Continue through uncommitted
work unless a genuine technical dependency requires a checkpoint.

Work only in `C:\Users\jimk7\Desktop\Projects\ComputerNetworks\MarsVanet-Advanced` (GitHub jimmathewk21/MarsVanet-Advanced).
The original MarsVanet repository is out of scope. Inspect HEAD, the working
tree and existing instructions first. Preserve user changes. Use repository-
scoped permissions, and obtain approval for destructive operations, deployment
or paid external services. Credentials and global configuration stay outside
the task. Continue through the stages below without routine approval. Stop
for genuine blockers, incompatible approved requirements or permission and
cost limits. Sandbox controls still apply.

## Stage 5C — targeted compatibility review
Read existing adaptive trust, methodology fidelity, traffic features, baseline preprocessing, doubt, scheduler, M4 contracts and dashboard documentation; inspect corresponding code/tests. Verify Stage 4F checkpoint rather than assuming a hash or test count. Establish targeted baseline tests and a small reproducible performance baseline. Identify reusable statistics, update hooks, identity ledger, profile publication, data export, UI and API. Record findings and exact implementation plan; this phase is read-only except documentation. Then proceed automatically if compatible. Preserve legacy and existing adaptive modes as comparison baselines. Do not casually change M1–M4 thresholds, safety exceptions or evidence eligibility.

## Approved research architecture
Four adaptive variables: regional/individual Alpha (penalty), Beta (recovery), K (evidence requirement), R0 (identity-aware initial/restored reputation). Alpha regional Random Forest; Beta hybrid deterministic individual calculation with selective bounded RF correction; K offline optimization; modular identity-aware R0. These are design choices, not validated models. Use deterministic fallback when trained artifacts or eligible inputs are unavailable. No fabricated labels, training data, model weights or claims of superiority.

Preserve reputation update semantics: invalid R'=max(0,R-alpha*severity); eligible recovery R'=min(1,R+beta), subject to distinct consecutive valid observations, elapsed time and time-based recovery caps. Bounds alpha .01–.33, beta .02–.25, prior .50–.95, confidence 0–1. Verify K bounds and exact legacy gates in repository. Preserve reputation across handover, apply new regional parameters prospectively, age confidence, avoid boundary oscillation and arbitrary recovery.

Candidate approved relationships (verify definitions and provenance before implementation):
- alpha_i=clip(alpha_r*(1+eta*C_B*B_i),.01,.33), C_B is behavioural evidence confidence; gate regional/individual influence on supported evidence, never equate confidence with innocence.
- beta_i=clip(beta_ind*(1-eta_r*A_r*ROR_r),.02,.25); ROR=min(O,P,E). Recover exact feature definitions and units from available design records; do not silently assign meanings to undefined symbols. Beta ML correction bounded, selective, cached and optional.
- K=f(long-term IBS, aggregate IOQ); earlier candidate K=Kmin+(Kmax-Kmin)*(1-S). Resolve S definition from approved records or document a provisional candidate. H=Hmin+(Hmax-Hmin)*IBS_short; effective evidence decays with elapsed time, not tick count. C*=n_eff/(n_eff+K).
- R0: known identity restores stored reputation with aged confidence, unfamiliar identity gets bounded prior and zero confidence. No automatic reputation transfer based on physical similarity alone.

## Eight binding conflict decisions
1. E: experimental comparison, starting with evidence-gated regional influence. Cache regional Alpha and individual BEC; prevent unsupported regional effects.
2. E: start with separated observation-level quality and aggregate quality/coverage; avoid double-counting the same quality signal. Incremental statistics.
3. E: start with separate long-term stability for K and short-term stability for half-life. Compare K-only, half-life-only, shared IBS, separated IBS offline.
4. D: independent evidence with delayed bounded regional updates. Separate runtime observations, independently supported deduplicated incidents, and offline simulation truth. Runtime VA_r=1000*sum(severity_j*time_weight_j)/compatible weighted vehicle-hours. Undefined exposure is unavailable, not zero. Reputation/doubt/mitigation alone cannot admit an incident. Reuse eligible independent evidence; do not trigger M4 for every anomaly. Ground truth never enters runtime inference or admission.
5. E: start with bounded evidence-gated confidence growth: C_new=min(C*,C_old+delta_C*w_new), w_new=0 without new distinct eligible evidence. Apply ageing and ensure duplicate/replayed observations cannot unlock growth. Compare unrestricted, gated, frozen K, bounded gated offline.
6. E: start with separate routine, targeted investigation and random-audit channels; maintain provenance and fixed-size accumulators. Routine channel initially estimates general behaviour. Audits are conditional on eligible population, not globally representative. Compare pooled, routine-only, weighted, separated channels. M4 does not directly update M3 reputation without explicit validated eligibility.
7. E: start with provisional trust and selective physical continuity checks. Indexed address history, zero confidence for new identity, bounded candidate searches using existing M3 position/velocity/direction/handover evidence. Address matches alone are not cryptographic authentication; flag ambiguity, do not transfer penalties based on similarity. Compare address-only, provisional, continuity-only, hybrid. No claim of secure identity.
8. E: start with recurrence-protected behavioural score. Z=w1*(1-VBR)+w2*HVS+w3*normalized_VRR; B_base=2*Z-1; if sufficiently supported recurrence exceeds threshold, B=max(B_base,0), otherwise B=B_base. Nonnegative normalized weights summing to one; explicit missingness/support gates. Compare original severity-only B=2*mean_severity-1, valid/invalid weighted evidence, combined score, protected score. Reuse cached features; no additional ML inference.

E means implement selected operational candidate and retain alternative approaches as isolated offline experiment configurations, not simultaneously running production models. Constants, thresholds, feature definitions, RF hyperparameters, retention and budgets not established by approved records must be labeled provisional and configurable. Never silently invent an authoritative equation. Where an unresolved definition is essential, implement independently safe components and record a precise blocker for that component; continue unrelated work.

## Execution sequence (proposed stage names; adapt to actual repository)
5D: contracts, configuration, provenance, shared incremental evidence engine, deduplication, missingness, bounded retention and confidence tests.
5E: independent incident admission and exposure accounting, regional profile cache and publication; deterministic fallback; Alpha and recurrence safeguard.
5F: Beta, K, evidence ageing, bounded confidence, identity restoration and selective continuity; preserve legacy recovery gates.
5G: offline dataset/feature pipeline, RF training and K optimization harness; train only on suitable data, group splits by run/seed/region before preprocessing, separate calibration and held-out test, prevent leakage. If insufficient data, ship harness and explicit unavailable model state, not invented fitted results. Compare simple baselines and document target/objective/constraints before fitting.
5H: integrate versioned results into existing API/dashboard, authorized RSU/component sharing and research export; timestamps, provenance, freshness, missingness, fallback and resource diagnostics. Publish independently ready results promptly; no unrelated work blocks publication. Do not expose private vehicle histories publicly.
5I: targeted integration/regression tests, representative simulation smoke, reproducible benchmark and offline conflict ablations, documentation and handover. Stage 6 large-scale evaluation and paper claims remain separate; do not assert validated novelty.

## Performance and research gates
Independent M1–M3 protections never wait for RF or M4. Use bounded caches, incremental accumulators, selective inference, periodic/significant-change regional updates, bounded identity search and atomic versioned publication. Avoid repeated scans and redundant inference. No heavy dependency without demonstrated need. Measure p50/p95/p99 update and publication latency, CPU, peak/retained memory, inference counts, network bytes, safety PDR, throughput, detection/mitigation delay, false throttling, coverage and abstention. Record workload, seed, hardware, versions, sample counts and measurement limitations. Compare paired seeds/workloads with separate RNG streams. Keep runtime and offline labels separate. Do not report unmeasured costs as facts or invent numerical performance budgets; derive provisional budgets from baseline and document trade-offs. Use bounded experiment runs first; do not launch unbounded sweeps. Record skipped tests and unavailable Linux/browser validation honestly.

## Persistent operation and completion
Merge compatible instructions into existing AGENTS.md, do not overwrite it blindly. Create/update docs/research/MATHEMATICAL_SPECIFICATION.md, DECISION_REGISTER.md and docs/development/IMPLEMENTATION_PLAN.md, PROGRESS.md, PERFORMANCE_BUDGET.md, HANDOVER.md (reuse equivalent existing files instead of duplicating). Record source of each equation, approved versus provisional status, exact units, update order, corner cases, tests and unresolved definitions. After each stage update progress, changed files, commands/results, performance, remaining tasks and blockers. Use targeted tests after each change, broader regression at integration milestones; fix regressions before proceeding. No repetitive full audits. Resume from progress file on context/session interruption. Continue automatically through safe remaining tasks. At completion report verified results, remaining limitations, diff summary, suggested simple commit message and user-owned Git steps. Do not claim completion merely because code exists.
