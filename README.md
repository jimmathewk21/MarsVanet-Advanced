# MarsNet 3.0

MarsNet 3.0 is an independent research and software development
project by Jim Mathew K, focused on adaptive security, intelligent
trust management, and denial-of-service mitigation in Software-Defined
Vehicular Ad Hoc Networks (SDN-VANETs).

The project extends the original MarsVanet academic baseline into a
standalone, modular simulation and research platform, incorporating
advanced vehicle mobility, programmable SDN policies, adaptive regional
trust, opt-in semantic verification and offline trust research.

The GUI uses software-modeled networking. Optional native SUMO supplies vehicle
motion through TraCI. The original Ryu and Mininet-WiFi baselines and evidence
are separate research workflows.

## Installation and startup

Use a full checkout and Python 3.10 or newer. The application and Python tests
use the standard library, so standalone operation requires no package installation.
Node.js is optional and only needed for frontend
tests. SUMO and its bundled TraCI tools are optional for native motion.
No browser frontend build is required.

From the repository root:

```powershell
python main.py
# Windows launcher with interpreter discovery:
.\START_WINDOWS.bat
# Run the server without opening a browser:
python main.py --no-browser --port 8765
```

Open http://127.0.0.1:8765. Use Ctrl+C to stop the server. From another working
directory, pass the absolute path to `main.py` or `START_WINDOWS.bat`.
The launcher also checks the MSYS2 UCRT Python installation on Windows.
See the [dashboard and API guide](docs/USER_GUIDE.md) and
[five-minute demonstration](docs/FINAL_DEMO_CHECKLIST.md).

## Architecture

```mermaid
flowchart LR
    Launch["main.py / START_WINDOWS.bat"] --> API["backend/api"]
    Browser["frontend"] <-->|"Local HTTP / JSON"| API
    API --> Engine["backend/core"]
    Engine --> Vehicles["backend/network"]
    Engine --> Mobility["backend/mobility"]
    Engine --> Policy["backend/security"]
    API --> Storage["backend/storage"]
    Storage --> Profiles["data/trust_profiles.sqlite3"]
    Policy --> Baselines["research/baselines pure helpers"]
    Mobility -. optional TraCI .-> SUMO["Native SUMO"]
    Experiment["research/experiments"] --> Engine
```

| Directory | Responsibility |
| --- | --- |
| `backend/` | API, simulator, vehicle state, mobility, defense policy and SQLite storage |
| `frontend/` | HTML, CSS and JavaScript dashboard |
| `simulation/sumo/`, `config/`, `data/` | Generated SUMO network, saved settings and runtime trust profiles |
| `research/baselines/` | Original Methodology1, Methodology2 and Methodology3 implementations |
| `research/benchmarks/`, `research/experiments/` | Benchmark planning and live adapters, simulation studies and validation |
| `research/archived_studies/` | Historical study evidence |
| `tests/`, `scripts/` | Application and benchmark suites, reproducibility utilities |
| `learning/` | Offline learning and profile publication contract |

See [project structure and migration mapping](docs/architecture/PROJECT_STRUCTURE.md)
and the [complete directory tree](docs/architecture/REPOSITORY_TREE.md).
`VisualUnified/` and `benchmark/` retain compatibility entry points.

## Trust and mobility

**Legacy M3** is the default and uses the original reputation formula.
**Adaptive regional trust** is selectable in the Control Center. It uses
synthetic regional profiles, distinct safety observations and a time-capped
recovery streak. Publish validated profiles offline with
`python -m backend.storage.trust_profiles regional_profiles.json` and restart
the server. See the [trust specification](docs/methodologies/ADAPTIVE_TRUST.md).

Built-in mobility is available immediately. To use native SUMO, make
`sumo` and `netconvert` available on PATH or via `SUMO_HOME`, then choose
**Native SUMO** in the dashboard. See [native reliability](docs/progress/SUMO_RELIABILITY.md).
The [learning boundary](learning/README.md) is offline.

The [Stage 2A traffic feature notes](docs/methodologies/M2_TRAFFIC_FEATURES.md)
explain the optional rolling observations and their limitations. Open **M2 Traffic
Intelligence** to inspect a vehicle's rolling windows and baseline evidence.
Collection is off by default. See the [dashboard integration guide](docs/methodologies/M2_DASHBOARD_INTEGRATION.md).
The [Stage 2C evidence](docs/methodologies/M2_STRUCTURED_EVIDENCE.md) and
[offline dataset workflow](docs/research/M2_DATASET_EXPORT.md) cover the
opt-in research interface, schemas and validation.

The [Stage 3B behavioral doubt observer](docs/methodologies/BEHAVIORAL_DOUBT.md)
reuses M2 and M3 evidence through an opt-in Python interface. The
[Stage 3C verification scheduler](docs/methodologies/VERIFICATION_SCHEDULING.md)
uses those results to queue bounded investigation advisories and authorized
claim requests for an in-process consumer. The [Doubt & Verification dashboard](docs/methodologies/DOUBT_VERIFICATION_DASHBOARD.md)
shows current evidence, queue state, and scheduler outcomes with next-run
opt-in controls. See
[MarsNet 3.0 progress](docs/progress/MARSNET_3_PROGRESS.md) for the current checkpoint.

Stage 4B adds [opt-in structured M4 messages and a bounded claim registry](docs/methodologies/M4_STRUCTURED_MESSAGES.md)
for in-process simulation experiments. The delivery and authority interfaces
prepare claims for the [passive-first design](docs/methodologies/HYBRID_VERIFICATION_ARCHITECTURE.md).
Stage 4C adds [synthetic sensors and passive/active evidence collection](docs/methodologies/M4_HYBRID_EVIDENCE_COLLECTION.md).
Research callers can inspect delivered observations and explicitly query
witnesses through the modeled network.
Stage 4D adds [pure experimental corroboration](docs/methodologies/M4_MATHEMATICAL_CORROBORATION.md)
with three comparison methods, provenance grouping, and explainable decision
gates. The assessor operates on delivered snapshots outside the live scheduler.
Stage 4E adds [opt-in live hybrid verification](docs/methodologies/M4_LIVE_HYBRID_VERIFICATION.md)
with Stage 3 handoffs, passive-first sessions and bounded internal outcomes.
Stage 4F adds the [M4 Hybrid Verification dashboard and ten reproducible scenarios](docs/methodologies/M4_DASHBOARD_AND_SCENARIOS.md).
The tab inspects delivered claims, witness provenance, mathematical assessments,
and recent outcomes. Live verification is disabled by default. The methodology
documents the experimental controls, safety contention, and false corroboration case.

Stage 5 adds an opt-in research track for candidate Alpha, Beta, K, initial or
restored reputation, and evidence confidence alongside existing enforcement.
The [Stage 5 handover](docs/development/HANDOVER.md) covers activation,
scope, optional offline learning and reproduction.

## Tests and evidence

```powershell
python -m unittest discover -s tests -v
node --test tests/frontend/test_dashboard_ui.js
$env:RUN_NATIVE_SUMO = '1'
python -m unittest tests.native.test_sumo_native -v
Remove-Item Env:RUN_NATIVE_SUMO
python -m scripts.check_replay
python -m unittest discover -s research/baselines/Methodology2/tests -v
python -m unittest discover -s research/baselines/Methodology3 -p 'test*.py' -v
```

For Windows benchmark planning see the [benchmark guide](research/benchmarks/README.md).
The [Stage 7J acceptance record](docs/development/STAGE7J_PORTABLE_ACCEPTANCE.md)
documents the supported Windows configuration, integrated experiments and
outstanding native requirements. The native Ryu and Mininet-WiFi workflows
require their separate Linux environment. See the [historical research overview](docs/research/ORIGINAL_REPOSITORY.md)
and the [archived 90-run simulator study](research/archived_studies/study-v1/REPORT.md).
