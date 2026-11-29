# Directory tree

Version control internals and generated caches are omitted. The `config/` and `data/` directories are created when the app needs them.

```text
MarsVanet-Advanced/
+-- backend/
|   +-- api/
|   +-- core/
|   +-- mobility/
|   +-- network/
|   +-- security/
|   |   +-- m1_static/
|   |   +-- m2_traffic/
|   |   +-- m3_adaptive_trust/
|   +-- storage/
+-- benchmark/
+-- config/
+-- data/
+-- docs/
|   +-- architecture/
|   +-- methodologies/
|   +-- progress/
|   +-- research/
+-- frontend/
|   +-- pages/
|   +-- scripts/
|   +-- styles/
+-- learning/
+-- Patches/
+-- research/
|   +-- archived_studies/
|   |   +-- study-v1/
|   |   |   +-- combined__m1_only__seed-14__bd877e54debf/
|   |   |   +-- combined__m1_only__seed-15__bd877e54debf/
|   |   |   +-- combined__m1_only__seed-16__bd877e54debf/
|   |   |   +-- combined__m1_only__seed-17__bd877e54debf/
|   |   |   +-- combined__m1_only__seed-18__bd877e54debf/
|   |   |   +-- combined__m2_only__seed-14__bd877e54debf/
|   |   |   +-- combined__m2_only__seed-15__bd877e54debf/
|   |   |   +-- combined__m2_only__seed-16__bd877e54debf/
|   |   |   +-- combined__m2_only__seed-17__bd877e54debf/
|   |   |   +-- combined__m2_only__seed-18__bd877e54debf/
|   |   |   +-- combined__m3_only__seed-14__bd877e54debf/
|   |   |   +-- combined__m3_only__seed-15__bd877e54debf/
|   |   |   +-- combined__m3_only__seed-16__bd877e54debf/
|   |   |   +-- combined__m3_only__seed-17__bd877e54debf/
|   |   |   +-- combined__m3_only__seed-18__bd877e54debf/
|   |   |   +-- combined__no_defense__seed-14__bd877e54debf/
|   |   |   +-- combined__no_defense__seed-15__bd877e54debf/
|   |   |   +-- combined__no_defense__seed-16__bd877e54debf/
|   |   |   +-- combined__no_defense__seed-17__bd877e54debf/
|   |   |   +-- combined__no_defense__seed-18__bd877e54debf/
|   |   |   +-- combined__unified_dynamic__seed-14__bd877e54debf/
|   |   |   +-- combined__unified_dynamic__seed-15__bd877e54debf/
|   |   |   +-- combined__unified_dynamic__seed-16__bd877e54debf/
|   |   |   +-- combined__unified_dynamic__seed-17__bd877e54debf/
|   |   |   +-- combined__unified_dynamic__seed-18__bd877e54debf/
|   |   |   +-- combined__unified_static__seed-14__bd877e54debf/
|   |   |   +-- combined__unified_static__seed-15__bd877e54debf/
|   |   |   +-- combined__unified_static__seed-16__bd877e54debf/
|   |   |   +-- combined__unified_static__seed-17__bd877e54debf/
|   |   |   +-- combined__unified_static__seed-18__bd877e54debf/
|   |   |   +-- flood__m1_only__seed-14__bd877e54debf/
|   |   |   +-- flood__m1_only__seed-15__bd877e54debf/
|   |   |   +-- flood__m1_only__seed-16__bd877e54debf/
|   |   |   +-- flood__m1_only__seed-17__bd877e54debf/
|   |   |   +-- flood__m1_only__seed-18__bd877e54debf/
|   |   |   +-- flood__m2_only__seed-14__bd877e54debf/
|   |   |   +-- flood__m2_only__seed-15__bd877e54debf/
|   |   |   +-- flood__m2_only__seed-16__bd877e54debf/
|   |   |   +-- flood__m2_only__seed-17__bd877e54debf/
|   |   |   +-- flood__m2_only__seed-18__bd877e54debf/
|   |   |   +-- flood__m3_only__seed-14__bd877e54debf/
|   |   |   +-- flood__m3_only__seed-15__bd877e54debf/
|   |   |   +-- flood__m3_only__seed-16__bd877e54debf/
|   |   |   +-- flood__m3_only__seed-17__bd877e54debf/
|   |   |   +-- flood__m3_only__seed-18__bd877e54debf/
|   |   |   +-- flood__no_defense__seed-14__bd877e54debf/
|   |   |   +-- flood__no_defense__seed-15__bd877e54debf/
|   |   |   +-- flood__no_defense__seed-16__bd877e54debf/
|   |   |   +-- flood__no_defense__seed-17__bd877e54debf/
|   |   |   +-- flood__no_defense__seed-18__bd877e54debf/
|   |   |   +-- flood__unified_dynamic__seed-14__bd877e54debf/
|   |   |   +-- flood__unified_dynamic__seed-15__bd877e54debf/
|   |   |   +-- flood__unified_dynamic__seed-16__bd877e54debf/
|   |   |   +-- flood__unified_dynamic__seed-17__bd877e54debf/
|   |   |   +-- flood__unified_dynamic__seed-18__bd877e54debf/
|   |   |   +-- flood__unified_static__seed-14__bd877e54debf/
|   |   |   +-- flood__unified_static__seed-15__bd877e54debf/
|   |   |   +-- flood__unified_static__seed-16__bd877e54debf/
|   |   |   +-- flood__unified_static__seed-17__bd877e54debf/
|   |   |   +-- flood__unified_static__seed-18__bd877e54debf/
|   |   |   +-- normal__m1_only__seed-14__bd877e54debf/
|   |   |   +-- normal__m1_only__seed-15__bd877e54debf/
|   |   |   +-- normal__m1_only__seed-16__bd877e54debf/
|   |   |   +-- normal__m1_only__seed-17__bd877e54debf/
|   |   |   +-- normal__m1_only__seed-18__bd877e54debf/
|   |   |   +-- normal__m2_only__seed-14__bd877e54debf/
|   |   |   +-- normal__m2_only__seed-15__bd877e54debf/
|   |   |   +-- normal__m2_only__seed-16__bd877e54debf/
|   |   |   +-- normal__m2_only__seed-17__bd877e54debf/
|   |   |   +-- normal__m2_only__seed-18__bd877e54debf/
|   |   |   +-- normal__m3_only__seed-14__bd877e54debf/
|   |   |   +-- normal__m3_only__seed-15__bd877e54debf/
|   |   |   +-- normal__m3_only__seed-16__bd877e54debf/
|   |   |   +-- normal__m3_only__seed-17__bd877e54debf/
|   |   |   +-- normal__m3_only__seed-18__bd877e54debf/
|   |   |   +-- normal__no_defense__seed-14__bd877e54debf/
|   |   |   +-- normal__no_defense__seed-15__bd877e54debf/
|   |   |   +-- normal__no_defense__seed-16__bd877e54debf/
|   |   |   +-- normal__no_defense__seed-17__bd877e54debf/
|   |   |   +-- normal__no_defense__seed-18__bd877e54debf/
|   |   |   +-- normal__unified_dynamic__seed-14__bd877e54debf/
|   |   |   +-- normal__unified_dynamic__seed-15__bd877e54debf/
|   |   |   +-- normal__unified_dynamic__seed-16__bd877e54debf/
|   |   |   +-- normal__unified_dynamic__seed-17__bd877e54debf/
|   |   |   +-- normal__unified_dynamic__seed-18__bd877e54debf/
|   |   |   +-- normal__unified_static__seed-14__bd877e54debf/
|   |   |   +-- normal__unified_static__seed-15__bd877e54debf/
|   |   |   +-- normal__unified_static__seed-16__bd877e54debf/
|   |   |   +-- normal__unified_static__seed-17__bd877e54debf/
|   |   |   +-- normal__unified_static__seed-18__bd877e54debf/
|   +-- baselines/
|   |   +-- Methodology1/
|   |   |   +-- reports/
|   |   |   +-- scripts/
|   |   +-- Methodology2/
|   |   |   +-- controller_transition_backup/
|   |   |   +-- final_evidence/
|   |   |   +-- handover_test/
|   |   |   +-- results/
|   |   |   |   +-- runs/
|   |   |   |   |   +-- 20261028_003500_urban_baseline/
|   |   |   |   |   +-- 20261028_083924_highway_baseline/
|   |   |   |   |   +-- 20261028_090557_highway_stage1_metering/
|   |   |   |   |   +-- 20261028_090636_highway_stage2_block/
|   |   |   |   |   +-- 20261028_093524_highway_stage1_live/
|   |   |   |   |   +-- 20261028_093544_highway_stage2_live/
|   |   |   +-- scenarios/
|   |   |   |   +-- highway/
|   |   |   |   +-- urban/
|   |   |   +-- scripts/
|   |   |   +-- tests/
|   |   +-- Methodology3/
|   +-- benchmarks/
|   |   +-- tests/
|   +-- experiments/
+-- scripts/
+-- simulation/
|   +-- sumo/
+-- tests/
|   +-- frontend/
|   +-- integration/
|   |   +-- benchmarks/
|   +-- native/
|   +-- regression/
|   +-- unit/
+-- VisualUnified/
|   +-- docs/
|   +-- experiments/
|   +-- static/
|   +-- tests/
```
