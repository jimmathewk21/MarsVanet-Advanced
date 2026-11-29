# MarsNet 3.0 Stage 1 adaptive trust

## Baseline audit before implementation

| Area | Source and behavior |
| --- | --- |
| M1 | `engine.py` `_matching_static_rule`, `_policy_plan`, `_send`; `control_center.py` `matches`, `validate_rule`. Choose the enabled matching rule with highest numerical priority, then lowest rule ID. Predicates cover source/destination, IPv4, UDP ports, traffic and RSU. A static DROP precedes M2, and ALLOW does not override dynamic protection. Each active meter must admit the packet; preview shows the minimum cap. The original `Methodology1/scripts/dos_defense_static.py` installs a static UDP drop for 10.0.0.3. VisualUnified's example V07 rule is disabled by default. |
| M2 | `engine.py` `_m2_matches`, `_detect_attack`, `_threshold_context`; `methodology.py` `detector_config` loads `Methodology2/scripts/med2_config.py` and `mobility_detector.py`. Victim-bound non-safety UDP at the configured ingress is counted. `PacketRateTracker.rate` divides window count by observed span, substituting min(1 s, window) for spans below 1 s. Window defaults to 5 s. In METER use pre-meter counter delta / elapsed seconds at about 1 s intervals. `select_threshold` uses 90 pps for count ≥5 or mean speed <5 m/s, 150 for count ≤2 and mean speed ≥10 m/s, otherwise 120 including missing samples. At ≥2 handovers/min over a 60 s window, floor is 150 pps. `decide` uses rate ≥ threshold, 500 kbps Stage 1, 10 s dwell, 15 s meter lifetime and 30 s temporary block by default. |
| M3 input | `engine.py` `receive_safety_message`, `_send_safety`; `methodology.py` loads `Methodology3/safety_messages.py` `parse_safety_message` and `message_consistency.py` `MessageConsistencyChecker.check`. Only delivered controller-bound reports are scored, after parser/source identity checks. Peer copies are never scored. Reject speed outside 0–55 m/s (severity 0.8); accept a first plausible report; then require Δt > 0 (severity 0.8), Euclidean displacement ≤ max(previous speed, new speed) × Δt + 0.5 × 8 × Δt² + 10 m (severity 1.0 on violation), and abs(Δspeed)/Δt ≤ 8 m/s² (severity 0.7). Nonfinite checker input has severity 1.0. Only a consistent report advances the physical anchor. |
| M3 score and mitigation | `engine.py` `_observe_reputation`; `methodology.py` `update_reputation`, `reputation_policy` wrap `Methodology3/reputation_engine.py` `ReputationEngine.update/get_decision`. Start R=1. Invalid: round(max(0, R − 0.20 × clamp(severity,0,1)),10), clear streak. Valid: increment streak; every 5, round(min(1, R + 0.02),10) and clear streak. R≥.80 NORMAL; .60–<.80 MONITOR; .40–<.60 500 kbps; .20–<.40 200 kbps; <.20 100 kbps. Safety packets are exempt from M3 meters. |
| Identity and replay | `engine.py` `_initialize_vehicles`, `_associate`, `_move` hold per-ID state for 12 vehicles, one selected attack source and three RSUs. Association uses nearest in-range RSU, with 12 m hysteresis in lane_v2 and a 5 s reconnect handover window. Native SUMO changes motion/activity. `run_experiments.py` `EvidenceEngine` uses legacy mobility, seeded RNG and isolated settings, with archived study artifacts kept intact. |

Pre-change seed 14, legacy mobility, combined scenario, 600 steps of 0.1 s:
sorted JSON status SHA-256 `cfaf6538a82af365dd4bfc736a4897e9dedf8aad6a0e6040280896a16f341a2e`.

The original parser accepts 1–1024 UTF-8 bytes, requires exactly the fields
`vehicle_id, timestamp, x, y, speed`, and rejects duplicate keys, nonfinite
numbers, and values outside its encoding bounds. VisualUnified binds the
reported ID to the modeled source before scoring. The native M3 controller
binds the original station identities through its own ingress adapter.

## Adaptive policy

Select **Adaptive regional trust** in the Control Center's Adaptive trust
configuration. The selector and recovery controls use the existing saved
settings mechanism. Legacy is the default. The inspector shows current region,
the active profile's weights, K, regional prior, initial prior, confidence and
classification, plus the zone and version at the last scored observation.
The report includes the catalog snapshot and latest per-source decisions.

Each vehicle starts its first adaptive session at the regional prior with zero
confidence and the PROVISIONAL classification. Positions come from the modeled
vehicle, so changing BSM coordinates cannot change the selected region. SUMO
vehicles receive their prior at their first active position. Region and RSU
changes retain the score, confidence, replay watermark, and recovery state.
Only an accepted observation changes trust. The next observation uses the
current regional weights. A fresh simulation resets scores. Changing trust
modes preserves both sets of scores and clears incomplete adaptive streaks.
The modes keep separate physical anchors and replay histories.

- Invalid: `R = max(0, R − alpha × severity)`. The original checker supplies
  severity. Reset the valid streak and its observation timer.
- Valid: start a streak on the first accepted valid report and increment its
  count for each subsequent distinct valid observation. Let `elapsed` be
  simulation receipt time since the first report in that streak. Award
  `R = min(1, R + beta)` only when count ≥ K, elapsed ≥ minimum recovery
  time (default 2 s), and `elapsed × cap ≥ min(beta, 1 − R)`
  (default cap 0.025 reputation points per simulated second). A reward starts
  a new streak. There is no retained credit after a reward or invalid report.
- Confidence: add the configured gain (default 0.10) up to 1 on an accepted
  valid observation at least 0.5 s after the last credited one. This models
  evidence separated in time, without asserting statistical independence.
  Profile confidence is separate metadata. It does not change the vehicle's
  confidence or its enforcement.
- Adaptive evidence requires strictly increasing source timestamps, including
  for invalid reports, and rejects future timestamps beyond the simulator's
  rounding tolerance. Replays and out-of-order arrivals are counted separately
  from physical violations. The existing controller ingress still excludes
  peer copies and checks source identity.

One distinct inconsistent observation makes the source SUSPICIOUS. Two
consecutive inconsistent observations confirm inconsistency. The original
score-to-meter thresholds apply only after confirmation. Confidence reaching
0.60 moves a provisional source to OBSERVED. Confidence or a low prior alone
cannot trigger a meter. Confirmation clears after a valid reward restores the
score to at least 0.60. M1 ordering, M2 detection and the independent meter
budgets still apply. Adaptive trust only changes the M3 decision.

## SQLite profile contract

The Windows server creates `data/trust_profiles.sqlite3` on first
start using the standard library. It caches the validated snapshot for the
lifetime of the server and fixes the freshness reference time at startup.
Restart after publishing to activate a new snapshot. Synthetic seed profiles
expire after 90 days from creation. Inject a catalog and explicit reference
time for repeatable adaptive experiments. Standalone engines default to a fixed
in-memory synthetic catalog, so tests and legacy study runners require no
profile database.

The `regional_profiles` table stores these fields:

| Columns | Format |
| --- | --- |
| `zone` | Text primary key |
| `xmin, ymin, xmax, ymax` | Modeled coordinates, lower inclusive and upper exclusive |
| `alpha, beta, k, prior` | IWF 0.01–0.33, VWF 0.02–0.25, integer K 1–1000, prior 0.50–0.95 |
| `source, synthetic, confidence` | Provenance label, explicit synthetic flag, profile confidence 0–1 |
| `observed_at, expires_at, updated_at` | UTC Unix seconds, with observed ≤ updated < expires |
| `version, model_version` | Positive integer profile revision and producer/model identifier |

| Example | Bounds (x, y) | IWF | VWF | K | Prior | Profile confidence | Version |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Synthetic west | [0,550), [0,660) | .16 | .04 | 5 | .70 | .50 | 1 / synthetic-1 |
| Synthetic east | [550,1100), [0,660) | .20 | .03 | 6 | .80 | .50 | 1 / synthetic-1 |
| Safe fallback | Uncovered or unusable profile | .12 | .02 | 5 | .75 | 0 | 1 / static-1 |

The first matching rectangle in zone-ID order wins. Missing, outside-map,
stale, future-dated or invalid profile data uses the safe fallback. A corrupt
catalog rejects the snapshot as a whole.

An offline producer can export a JSON array with every field named in the
schema above. Use a JSON Boolean for `synthetic` and prefix synthetic sources
with `Synthetic:`. Publish with:

```powershell
python -m backend.storage.trust_profiles regional_profiles.json
```

`--db` selects another path. The CLI validates the complete snapshot, requires
a higher version for modified existing zones, and replaces the catalog in one
SQLite transaction. Zones omitted from the publish are removed. Invalid data or
failed writes leave the previous snapshot intact.

## Future integration contracts

These are versioned interface proposals for later stages:

| Interface | Input | Output |
| --- | --- | --- |
| M2 feature extraction v1 | Vehicle ID, receipt time, current UDP rate, effective threshold, fresh associated peer count, speed in m/s, handovers/min, RSU and sample freshness | Nonnegative rate/threshold ratio plus bounded features with explicit scaling, validity flags and units. Missing data is null with a reason. Retain raw fields and threshold provenance. |
| Doubt Factor v1 | Identity-bound consistency result and severity, normalized M2 features, evidence freshness and confidence | Doubt in [0,1] or null, with reason codes, input references and model version. Geography or missing data alone supplies no attack evidence. |
| M4 event verification v1 | Event ID/type/time/position, authenticated reporter references when available, deduplicated independent observations, and modeled event window | UNVERIFIED, CORROBORATED or CONTRADICTED, with reasons, distinct source count and decision time. Keep event verification separate from personal trust until an approved policy connects them. |
| Offline profile generation v1 | Versioned, authorized dataset and modeled zone definitions | Validated complete profile snapshot using the SQLite contract, provenance and freshness above. Publish offline and reload at server startup. |

The seed zones are arbitrary simulation examples. The confidence heuristic and
physical checks are not calibrated detection metrics. Source attribution uses
simulator identity. Native SUMO supplies motion. SDN enforcement remains a
software simulation.

## Verification, 2026-11-29

From the repository root:

```powershell
$env:RUN_NATIVE_SUMO = '1'
python -m unittest discover -s tests -q
node --test tests/frontend/test_dashboard_ui.js
```

Windows Python passed 160 tests, including six native SUMO 1.27.1 cases.
JavaScript passed 20 tests. There were no final failures or skips. The
seed-14 legacy run matched the status hash recorded in the baseline audit.
The native suite covers existing mobility and disconnect/reconnect paths.
Adaptive paths were exercised using deterministic engine, SQLite and API
tests. Browser QA and real-world calibration remain pending. Stage 1 is
estimated at 95%, with 2–4 engineering hours for browser QA and a dashboard
smoke run with an independently published profile.
