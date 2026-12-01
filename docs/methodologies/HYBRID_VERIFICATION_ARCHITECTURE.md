# Stage 4A hybrid verification architecture

## Approved direction

Stage 4 starts with typed messages for collision-related lane obstruction.
M4 will receive existing Stage 3 handoffs and evaluate applicable independent
observations already on record. If passive evidence is insufficient and a
qualified additional viewpoint is available, it will query witnesses within
separate session and network budgets. Results will explain corroboration,
contradiction or a reason for an inconclusive outcome. Verification sits
outside the immediate forwarding decision. Urgent messages continue through
the existing forwarding policy while an investigation runs.

A claim asserts a predicate. An observation identifies a capture. An event
match groups potentially applicable captures. An outcome concerns a specific
predicate and validity window. Relays retain their original lineage and
contribute the original capture at most once. Positive and negative evidence
must cover the specified event window. Silence, loss and missed detection
leave that coverage unknown. Distinct vehicle IDs alone provide insufficient
evidence of independence.

An environment generator owns event truth. A synthetic sensor can read the
environment to produce imperfect observations. Runtime verification will
consume only delivered application evidence, bounded capability summaries,
and Stage 3 inputs. The offline evaluator joins separately recorded truth
after decisions. Runtime evidence omits attacker roles, scenario labels and
hidden event identifiers. Existing motion telemetry, RSU coverage and safety
plausibility checks supply context. Independent event sensing is future work.

## Proposals requiring experimental review

The recommended initial experiment groups shared provenance and weights each
group by bounded observation quality and freshness. Compare with unweighted
and reputation-weighted methods. Keep agreement, evidence strength, effective
group support, conflict and uncertainty separate. M3 trust and confidence
come from behavioral checks and can share inputs. Their use as factual
reliability weights remains an experimental comparison. A single dominant
group, correlated reporting, or all sources being wrong together can still
defeat corroboration. Thresholds, normalization, sensor parameters, and
dependence rules need approval and calibration before use.

In future stages, preserve Stage 3 priority lanes, budgets, deduplication,
expiry and RNG. A vehicle advisory can select only a real, current claim in
that episode. A handoff begins work subject to separate M4 capacity. It does
not constitute a verified result. Candidate processing, witness queries and
terminal outcomes require separate resource accounting. No outcome implies
malicious intent or triggers an M3 penalty.

## Implementation sequence

1. Stage 4B delivers [structured messages and a bounded claim registry](M4_STRUCTURED_MESSAGES.md).
2. Stage 4C delivers [synthetic sensors, passive observations and witness transport primitives](M4_HYBRID_EVIDENCE_COLLECTION.md).
3. Stage 4D implements [experimental corroboration and provenance-based independence safeguards](M4_MATHEMATICAL_CORROBORATION.md).
4. Stage 4E implements [live session lifecycle, Stage 3 handoff integration and outcomes](M4_LIVE_HYBRID_VERIFICATION.md).
5. Stage 4F implements the [read-only M4 dashboard and controlled end-to-end scenarios](M4_DASHBOARD_AND_SCENARIOS.md).

Compare passive-only, active-only, all eligible claims, doubt-triggered
verification without audits and the hybrid configuration. Measure false
corroboration and contradiction, inconclusive and unopened claims, delay,
network overhead, saturation, and safety-message delivery. Use paired seeds
and separately held labels. Test sparse coverage, correlated observations and
communication failures. Field realism and scientific novelty remain research
questions.
