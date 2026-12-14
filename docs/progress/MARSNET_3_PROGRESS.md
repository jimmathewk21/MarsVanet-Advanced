# MarsNet 3.0 progress

| Stage | Checkpoint |
| --- | --- |
| 2D | `2a47685` adds the [opt-in M2 dashboard](../methodologies/M2_DASHBOARD_INTEGRATION.md). |
| 3A | Behavioral doubt, evidence uncertainty, and future verification priority were designed as distinct outputs. |
| 3B | The [behavioral doubt observer](../methodologies/BEHAVIORAL_DOUBT.md) exposes bounded M2/M3 observations and experimental calculations through an opt-in Python interface. |
| 3C | The [verification scheduler](../methodologies/VERIFICATION_SCHEDULING.md) adds opt-in eligibility, bounded scheduling, and an in-process dispatch boundary. |
| 3D | The [Doubt & Verification dashboard](../methodologies/DOUBT_VERIFICATION_DASHBOARD.md) adds opt-in next-run settings and read-only evidence, queue, and scheduler views. |

Stage 3B preserves the Stage 2D replay fingerprints in both trust modes.
Validation passed 384 Python tests and 23 JavaScript tests, including six
native SUMO and 134 historical methodology tests in the Python total.
Stage 3C reproduces the Stage 3B replay fingerprints and preserves Stage 3B
doubt results with scheduling enabled. Stage 3C validation passed 404
Python tests and 23 JavaScript tests. M4 and model calibration remain
research integration milestones.

Stage 3 is complete for its approved scope. Stage 3D reproduces the Stage 3C
replay fingerprints and compares polled and unpolled runs with identical
consumer actions. Validation passed 411 Python tests and 27 JavaScript tests,
including native SUMO cases.

| Stage | Checkpoint |
| --- | --- |
| 4A | The [hybrid architecture](../methodologies/HYBRID_VERIFICATION_ARCHITECTURE.md) defines passive-first evidence collection and ground-truth separation. |
| 4B | The [structured message and claim infrastructure](../methodologies/M4_STRUCTURED_MESSAGES.md) adds opt-in post-delivery ingress, a bounded registry and a typed authority adapter at checkpoint `fa64759`. |
| 4C | The [hybrid evidence collection infrastructure](../methodologies/M4_HYBRID_EVIDENCE_COLLECTION.md) adds opt-in synthetic capture, bounded passive evidence, historical witness discovery and explicit query/reply transport starting from `c201aad`. |
| 4D | The [mathematical assessor](../methodologies/M4_MATHEMATICAL_CORROBORATION.md) adds three pure comparison methods, provenance grouping, diagnostics and experimental decision gates starting from `3846aa7`. |
| 4E | [Live hybrid verification](../methodologies/M4_LIVE_HYBRID_VERIFICATION.md) consumes Stage 3 handoffs with bounded passive-first sessions and internal outcomes starting from `16588af`. |
| 4F | The [M4 dashboard and synthetic scenarios](../methodologies/M4_DASHBOARD_AND_SCENARIOS.md) expose next-run controls, bounded evidence and outcomes and ten end-to-end fixtures starting from `c60e8b4`. |

Stage 4B validation passed 425 Python tests and 27 JavaScript tests, with zero
failures or skips. The four default security replay hashes match `fa64759`.
Stage 4C validation passed 441 Python tests and 27 JavaScript tests, with zero
failures or skips. The four default replay hashes match `c201aad`.
Stage 4D validation passed 458 Python tests and 27 JavaScript tests, with zero
failures or skips. The four default replay hashes match `3846aa7`.
Stage 4E validation passed 479 Python tests and 27 JavaScript tests, with zero
failures or skips. The four default replay hashes match `16588af`.
Stage 4F validation passed 489 Python tests and 30 JavaScript tests, with
zero failures or skips and ten native SUMO tests included. The four
disabled-M4 replay hashes match `c60e8b4`. Enabled matched runs preserve
outcomes and randomness with and without dashboard polling. The constrained
capacity probe reproduces the one-packet safety delivery reduction when
background offers precede safety traffic. The scenario suite also
demonstrates false corroboration from apparently independent witnesses.
Stage 4 is complete for its approved scope.

Stage 5 proceeded from the committed Stage 4F checkpoint `6c0f370`.
Stages 5C–5I add an experimental candidate runtime, optional offline fitting,
and local inspection while retaining the comparison modes. The [Stage 5
progress record](../development/PROGRESS.md) tracks validation and outstanding
research definitions. Stage 6 awaits project-owner approval.
