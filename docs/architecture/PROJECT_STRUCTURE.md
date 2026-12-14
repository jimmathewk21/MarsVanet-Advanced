# Project structure

## Dependencies

- `main.py` runs `backend.api.server`. The server owns the engine worker,
  localhost routes, static asset lookup and settings persistence.
- `backend.core.engine` owns the simulation clock, packet paths, policy
  precedence, association and scenario state. Vehicle snapshots and per-source
  state live under `backend.network`. This keeps state mutation and packet
  accounting together in the same simulation transaction.
- `backend.mobility.layout` defines built-in map and routes. The lane planner and
  native TraCI bridge are independent mobility implementations.
- `backend.security.m1_static` implements match/action rules and rule analysis.
  `m2_traffic` bridges to the original detector. `m3_adaptive_trust` owns
  the adaptive reputation state and the adapter for original M3 helpers.
  `_baseline_loader.py` loads the pure helper files by absolute path without
  starting the original Ryu apps.
- `backend.storage.trust_profiles` validates, publishes and reads the SQLite
  snapshot. Runtime state is local and ignored in Git. Learning code can
  publish a validated profile snapshot without importing the simulator.
- `backend.security.m2_traffic.evidence` provides internal, opt-in observations
  of the existing simulator. `backend.api.m2_traffic` projects one selected
  vehicle's current observations into an opt-in state response. The frontend's
  `m2-traffic.js` uses the existing state poll. `research.experiments.export_features` and
  `validate_dataset` run or validate offline datasets, with separately joined
  scenario labels and ignored output under `data/traffic_datasets/`.
- `backend.security.doubt` contains the Stage 3B immutable evidence contracts,
  pure calculations and bounded observation state. The engine captures existing
  M3 outcomes and reads guarded Stage 2C samples after preprocessing publishes.
  Python consumers opt in with `DoubtSettings` and read `SimEngine.latest_doubt`.
  See [behavioral doubt](../methodologies/BEHAVIORAL_DOUBT.md).
- `backend.security.verification` consumes immutable doubt results after
  publication. It handles eligibility, pending capacity, dispatch budgets,
  simulation-time expiry and audit sampling. The engine provides opt-in Python
  methods for typed claim submission, snapshots, and consumer pull. See
  [verification scheduling](../methodologies/VERIFICATION_SCHEDULING.md).
- `backend.api.doubt_verification` adapts the read-only Stage 3 snapshots for
  the optional dashboard projection. `doubt-verification.js` shares the
  dashboard's vehicle selection and existing state poll. See the
  [Doubt & Verification dashboard](../methodologies/DOUBT_VERIFICATION_DASHBOARD.md).
- `backend.security.m4` owns Stage 4B's immutable message and claim contracts,
  post-delivery ingress, bounded claim registry, and typed criticality adapter.
  Opt-in callers use `SimEngine.send_application_message`. See the
  [structured message contract](../methodologies/M4_STRUCTURED_MESSAGES.md).
- Stage 4C's `backend.security.m4.collection` binds delivered observations,
  the repository, witness discovery and explicit queries. Synthetic event
  truth and sensor simulation live under `research.synthetic_m4` and are
  absent from runtime evidence inputs. See the
  [hybrid collection methodology](../methodologies/M4_HYBRID_EVIDENCE_COLLECTION.md).
- Stage 4D uses `backend.security.m4.corroboration` for pure assessment,
  `independence` for dependency grouping and `assessment` for typed settings
  and outputs. The optional Stage 4E engine adapter invokes the pure assessment
  outside the engine lock. See the
  [corroboration methodology](../methodologies/M4_MATHEMATICAL_CORROBORATION.md).
- `backend.security.m4.manager`, `sessions` and `outcomes` own the live
  passive-first lifecycle, bounded budgets and internal snapshots.
  `backend.core.m4_runtime` supplies narrow runtime metadata and Stage 3/4C
  operations. See [live hybrid verification](../methodologies/M4_LIVE_HYBRID_VERIFICATION.md).
- `backend.api.m4_dashboard` projects bounded immutable M4 data into opt-in
  state polls. `frontend/scripts/m4-verification.js` renders selected evidence
  using the shared poll and vehicle selection. `research.synthetic_m4.scenarios`
  drives explicit fixture runs through actual application ingress and the live
  scheduler. See the [M4 dashboard and scenario methodology](../methodologies/M4_DASHBOARD_AND_SCENARIOS.md).
- `backend.security.stage5` owns candidate evidence, continuity, regional
  publication and bounded portable inference. `backend.api.stage5` and
  `frontend/scripts/stage5.js` expose the selected local result. Optional
  fitting and K search are separate in `learning/stage5.py`. See the
  [Stage 5 handover](../development/HANDOVER.md).
- `research.experiments` calls the engine in process for repeatable simulation.
  The Linux benchmark uses its own topology and controller processes.
- `frontend` has no build step. Existing browser URLs `/`, `/index.html`,
  `/app.js`, and `/styles.css` still work. HTTP API names and payloads are
  documented in the [user guide](../USER_GUIDE.md).

## Old to new paths

| Before | After |
| --- | --- |
| `VisualUnified/run.py` | `main.py` delegates to `backend/api/server.py` |
| `VisualUnified/engine.py` | `backend/core/engine.py`, with vehicle state in `backend/network/vehicle.py` and geometry in `backend/mobility/layout.py` |
| `VisualUnified/control_center.py` | `backend/security/m1_static/rules.py` |
| `VisualUnified/methodology.py` | `backend/security/_baseline_loader.py`, `m2_traffic/detector.py`, `m3_adaptive_trust/legacy.py`; compatibility exports in `baseline_policies.py` |
| `VisualUnified/adaptive_trust.py` | `backend/security/m3_adaptive_trust/reputation.py` |
| `VisualUnified/trust_profiles.py` | `backend/storage/trust_profiles.py` |
| `VisualUnified/mobility.py`, `sumo_tools.py` | `backend/mobility/lanes.py`, `backend/mobility/sumo.py` |
| `VisualUnified/static/{index.html,styles.css,app.js}` | `frontend/pages/index.html`, `frontend/styles/styles.css`, `frontend/scripts/app.js` |
| `VisualUnified/START_WINDOWS.bat` | `START_WINDOWS.bat` |
| `VisualUnified/controller_settings.json` | `config/controller_settings.json` |
| `VisualUnified/trust_profiles.sqlite3` | `data/trust_profiles.sqlite3` |
| `VisualUnified/sumo/` | `simulation/sumo/` |
| `Methodology1/`, `Methodology2/`, `Methodology3/` | Same names in `research/baselines/` |
| `benchmark/` | `research/benchmarks/`; suite in `tests/integration/benchmarks/` |
| `VisualUnified/{run_comparison,run_experiments,validate_experiments,smoke_phase1}.py` | Same filenames in `research/experiments/` |
| `VisualUnified/experiments/study-v1/` | `research/archived_studies/study-v1/` |
| `VisualUnified/tests/` | `tests/{unit,integration,regression,native,frontend}/` |
| `VisualUnified/README.md`, `VisualUnified/docs/` | `docs/USER_GUIDE.md` and `docs/{methodologies,research,progress}/`, with the demo and Control Center guides at `docs/` |
| Previous root `README.md` research sections | `docs/research/ORIGINAL_REPOSITORY.md` |

See the [complete directory tree](REPOSITORY_TREE.md). Package boundaries
follow how the pieces run and how their data is stored. The layout does not
split on individual simulator methods or copy policy algorithms.

## Compatibility and cleanup

- Legacy `python VisualUnified/run.py`, `VisualUnified/START_WINDOWS.bat`, and
  the former research tool filenames forward to the canonical entry points.
  Legacy Python module imports in `VisualUnified` resolve to the canonical
  modules. Standalone app modules use package-qualified imports.
- When the new settings file is absent, startup can read the old file.
  The next settings save uses `config/`. A preexisting legacy SQLite database
  is used if the new database is absent. Prefer publishing into `data/`.
  No local saved settings or regional database was present at the time of
  migration. Existing generated SUMO inputs moved with their directory.
- Benchmark scripts at `benchmark/` forward to the relocated code. The
  `benchmark` import namespace remains available. Existing output directories
  passed under either benchmark location are still protected against overwrite.
- Original methodology folders moved together. Run their scripts from the
  appropriate baseline directory or update any absolute VM paths. Old git
  paths in archived manifests remain part of the record. The archive validator
  maps historical source paths to current files and still reports source drift.
- `Patches/marsvanet-corrections.patch` contains a historical correction in
  pre-migration paths. No runtime or test imports it. Keep it as provenance
  until the project owner confirms it is redundant. Applying the old patch
  verbatim would target the previous layout.
- Ignored Python caches and now-empty pre-migration directories can be removed
  after local review. The compatibility launchers are still useful to existing
  users. Generated SUMO files, settings, and regional databases have separate
  runtime locations. No historical file was purged.

## Validation on Windows, 2026-11-29

| Suite | Before | After |
| --- | ---: | ---: |
| Application, including native SUMO | 160 | Included in central suite |
| Benchmark | 41 | Included in central suite |
| Central suite, including native SUMO 1.27.1 | 201 across two suites | 203 |
| Original Methodology2 | 72 | 72 |
| Original Methodology3 | 62 | 62 |
| JavaScript | 20 | 20 |

Final tests had zero failures and zero skips. The two additional central
tests start the real server from both the repository and a temporary directory,
check asset bytes and settings reload, and verify both entry points' help.
The application and benchmark resolved paths without requiring the old
working directory.

All four replay SHA-256 values matched before and after migration. Reproduce
with `python -m scripts.check_replay`. It runs seed 14, combined scenario, and
600 steps of 0.1 seconds per mode.

| Replay | Matching SHA-256 |
| --- | --- |
| Legacy status | `cfaf6538a82af365dd4bfc736a4897e9dedf8aad6a0e6040280896a16f341a2e` |
| Legacy report | `72035284d38c3ab9aec2d630cf88b6b36652867b841ea92078cbd33d06585de9` |
| Adaptive status | `0c57132ad02fda4c89bd8cb486e3d92af801848490831e86fb7e79c84c8c6ff6` |
| Adaptive report | `e2365e2068c6e450479125bafca954a01820e73a45ca5221784374f6c04e6ca9` |

The 288 study files and all 184 files in the three methodology directories
(excluding Python caches) matched the pre-migration fingerprints. The study
validator checked 287 listed hashes and nine SVGs and independently recounted
1,362,030 packets across 90 runs. It reports source drift for the moved and
refactored runner, engine and adapter as expected. This leaves the archived
report tied to its historical source revisions.

Local restructuring and validation are complete. Allow 2-4 engineering hours
for optional browser interaction and live Linux Ryu/OVS smoke testing. Neither
was performed during the migration. The offline learning contract remains a
documentation boundary for a later stage.
