# MarsNet 3.0 progress

| Stage | Checkpoint |
| --- | --- |
| 2D | `2a47685` adds the [opt-in M2 dashboard](../methodologies/M2_DASHBOARD_INTEGRATION.md). |
| 3A | Behavioral doubt, evidence uncertainty, and future verification priority were designed as distinct outputs. |
| 3B | The [behavioral doubt observer](../methodologies/BEHAVIORAL_DOUBT.md) exposes bounded M2/M3 observations and experimental calculations through an opt-in Python interface. |
| 3C | The [verification scheduler](../methodologies/VERIFICATION_SCHEDULING.md) adds opt-in eligibility, bounded scheduling, and an in-process dispatch boundary. |
| 3D | Dashboard integration and validation await project-owner approval. Estimated effort is 7–11 hours. |

Stage 3B preserves the Stage 2D replay fingerprints in both trust modes.
Validation passed 384 Python tests and 23 JavaScript tests, including six
native SUMO and 134 historical methodology tests in the Python total.
Stage 3C reproduces the Stage 3B replay fingerprints and preserves Stage 3B
doubt results with scheduling enabled. Stage 3C validation passed 404
Python tests and 23 JavaScript tests. M4 and model calibration remain
research integration milestones.
