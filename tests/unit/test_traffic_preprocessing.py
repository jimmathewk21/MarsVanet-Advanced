"""Stage 2B baseline statistics, admission, chronology and policy isolation."""
from dataclasses import FrozenInstanceError
from math import log, sqrt
from types import SimpleNamespace
import unittest

from backend.core.engine import SimEngine
from backend.security.m2_traffic.baseline import (
    BaselineSettings, ReferenceBank, TrafficPreprocessing, fit_offline,
)
from backend.security.m2_traffic.preprocessing import SCHEMA, prepare_observation, transform
from backend.security.m2_traffic.windows import WindowLengths


DONORS = ("V01", "V02", "V03")
FAST = BaselineSettings(min_samples=3, min_vehicles=3, samples_per_vehicle=1, max_samples=8)


def motion(region="west", rsu="RSU-1", speed=6):
    return dict(zone=region, rsu=rsu, associated_vehicle_count=3, speed_mps=speed)


def snapshot(now, pps=10, *, seconds=5, quality="complete", context=None, safety=None,
             incoming=2, burstiness=.5, peer_share=.8):
    return dict(time=now, active=quality != "inactive", motion=context or motion(),
                windows={"medium": dict(window_seconds=seconds,
                                        observed_seconds=seconds if quality == "complete" else 0,
                                        quality=quality, outgoing={
                                            "packets": pps * seconds,
                                            "packets_per_second": pps,
                                            "bytes_per_second": 100 * pps,
                                            "packet_size_mean_bytes": 100,
                                            "burstiness_cv": burstiness,
                                            "peer_concentration": peer_share,
                                            "safety_packets_per_second": 2,
                                            "communication_counts": {"V2I": pps * seconds},
                                        },
                                        incoming={"packets_per_second": incoming},
                                        safety={"counts": {"consistent": 4} if safety is None else safety})})


def obs(vehicle, now, pps=10, **kwargs):
    return prepare_observation(vehicle, snapshot(now, pps, **kwargs))


def fit_bank(*, settings=FAST, values=(10, 10, 10)):
    bank = ReferenceBank(settings)
    for vehicle, value in zip(DONORS, values):
        bank.admit(obs(vehicle, 5, value))
    return bank


class ReferenceTests(unittest.TestCase):
    def test_hierarchy_and_duration_partition(self):
        bank = fit_bank()
        for context, scope in ((motion(), "local"), (motion(rsu="RSU-2"), "regional"),
                               (motion(region="east"), "global"), (motion(region="fallback"), "global")):
            with self.subTest(scope=scope, context=context):
                report = transform(obs("V04", 10, context=context), bank)
                row = report["baseline"]
                self.assertEqual((row.key[0], row.count, row.vehicles, row.context_coverage), (scope, 3, 3, 1))
                self.assertEqual(report["baseline_age_seconds"], 5)
        self.assertEqual(transform(obs("V04", 10, seconds=1), bank)["reference_reason"], "insufficient_reference")
        self.assertEqual(transform(obs("V04", 9), bank)["reference_reason"], "insufficient_reference")

    def test_log_mean_population_variance_and_robust_deviation(self):
        bank = fit_bank(values=(1, 3, 7))
        result = transform(obs("V04", 10, 5), bank)
        stats = result["baseline"].features[0]
        self.assertEqual(result["schema"], SCHEMA)
        self.assertAlmostEqual(stats.mean, log(4))
        self.assertAlmostEqual(stats.variance, 2 * log(2) ** 2 / 3)
        self.assertAlmostEqual(stats.std, sqrt(stats.variance))
        self.assertAlmostEqual(stats.median, log(4))
        self.assertAlmostEqual(stats.mad, log(2))
        value = result["features"]["outgoing_pps"]
        self.assertEqual((value["raw"], value["unit"], value["scale"]), (5, "packets/s", "log1p"))
        self.assertAlmostEqual(value["standardized"], (log(6) - log(4)) / sqrt(stats.variance))
        self.assertAlmostEqual(value["deviation"], (log(6) - log(4)) / (6 * 1.4826 * log(2)))

    def test_zero_variance_missing_invalid_and_trimmed_features(self):
        bank = fit_bank()
        normal = transform(obs("V04", 10, incoming=None), bank)
        self.assertIsNone(normal["features"]["outgoing_pps"]["standardized"])
        self.assertEqual(normal["features"]["outgoing_pps"]["deviation"], 0)
        self.assertTrue(normal["features"]["incoming_pps"]["missing"])
        self.assertIsNone(normal["features"]["incoming_pps"]["deviation"])
        for raw, clipped in ((1e6, 1), (0, -1)):
            value = transform(obs("V04", 10, raw), bank)["features"]["outgoing_pps"]
            self.assertEqual(value["deviation"], clipped)
        for invalid in (float("nan"), float("inf"), -1, 1.2):
            result = transform(obs("V04", 10, peer_share=invalid), bank)
            self.assertFalse(result["valid"])
            self.assertTrue(result["features"]["outgoing_peer_share"]["invalid"])
            self.assertIsNone(result["features"]["outgoing_pps"]["deviation"])
        for quality in ("truncated", "warming_up", "inactive"):
            result = transform(obs("V04", 10, quality=quality), bank)
            self.assertIsNone(result["baseline"])
            self.assertEqual(result["reference_reason"], quality)

    def test_overlap_distinct_source_cap_and_context_capacity(self):
        settings = BaselineSettings(max_contexts=3, max_samples=6)
        bank = ReferenceBank(settings)
        self.assertTrue(bank.admit(obs("V01", 5)))
        self.assertFalse(bank.admit(obs("V01", 5)))
        self.assertFalse(bank.admit(obs("V01", 9)))
        for t in range(10, 55, 5):
            bank.admit(obs("V01", t, context=motion(region=f"region-{t}")))
        global_cell = bank.cells["global", 5]
        self.assertEqual(global_cell.donors, {"V01": 2})
        self.assertEqual(len(bank.cells), 3)
        self.assertIsNone(transform(obs("V04", 55), bank)["baseline"])
        for t in range(55, 70, 5):
            for vehicle in ("V01", "V02", "V03", "V04", "V05"):
                bank.admit(obs(vehicle, t))
        for cell in bank.cells.values():
            self.assertLessEqual(len(cell.rows), 6)
            self.assertLessEqual(max(cell.donors.values(), default=0), 2)

    def test_frozen_offline_fit_cannot_refit_or_use_overlapping_training(self):
        training = tuple(obs(vehicle, 5) for vehicle in DONORS)
        frozen = fit_offline(iter(training), training_end=5, version="seed-14-training", settings=FAST)
        future = obs("V04", 10)
        first = transform(future, frozen)
        self.assertEqual(first, transform(future, frozen))
        self.assertEqual(first["reference_version"], "seed-14-training")
        self.assertFalse(hasattr(frozen, "admit"))
        with self.assertRaises(FrozenInstanceError):
            frozen.as_of = 6
        self.assertEqual(transform(obs("V04", 9.9), frozen)["reference_reason"], "overlaps_fit_period")
        with self.assertRaisesRegex(ValueError, "beyond cutoff"):
            fit_offline((*training, future), training_end=5, version="bad", settings=FAST)
        self.assertEqual(transform(obs("V04", 186), frozen)["reference_reason"], "stale_reference")
        bank = fit_bank()
        frozen_live = bank.freeze(5)
        bank.admit(obs("V01", 10, 20))
        self.assertEqual(transform(future, frozen_live)["baseline"].features[0].mean, log(11))


class ControlledCollector:
    lengths = WindowLengths()
    time = 0

    def __init__(self):
        self.vehicles = {v: SimpleNamespace(since=0, motion=motion()) for v in (*DONORS, "V04")}
        self.variants = {}

    def snapshot(self, vehicle, time):
        record = self.vehicles[vehicle]
        return snapshot(time, context=record.motion, **self.variants.get(vehicle, {}))


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.collector = ControlledCollector()
        self.pipeline = TrafficPreprocessing(self.collector, FAST)

    def tick(self, now, *, unsafe=(), enabled=True):
        self.pipeline.tick(now, self.collector, defenses_available=enabled, unsafe_sources=unsafe)

    def test_admission_delay_and_no_current_batch_leakage(self):
        self.tick(5)
        self.assertTrue(all(row["admission"] == "admission_delay" for row in self.pipeline.latest.values()))
        self.tick(9.5)
        self.assertEqual(self.pipeline.latest["V01"]["time"], 5)
        self.tick(10)
        self.assertTrue(all(row["baseline"] is None and row["admission"] == "admitted"
                            for row in self.pipeline.latest.values()))
        self.tick(15)
        self.assertTrue(all(row["baseline"].last_update == 10 for row in self.pipeline.latest.values()))
        self.tick(15)
        self.assertEqual(len(self.pipeline.references.cells["global", 5].rows), 4)

    def test_sustained_suspicion_and_missing_quality_cannot_seed_reference(self):
        self.collector.variants.update(V01={"safety": {"consistent": 0}},
                                       V02={"safety": {"inconsistent": 1, "consistent": 4}},
                                       V04={"pps": 100})
        for t in range(5, 100, 5):
            self.tick(t, unsafe=("V03",))
        self.assertEqual(self.pipeline.latest["V01"]["admission"], "insufficient_consistency_evidence")
        for vehicle in ("V02", "V03"):
            self.assertEqual(self.pipeline.latest[vehicle]["admission"], "recent_security_evidence")
            self.assertIsNone(self.pipeline.latest[vehicle]["baseline"])
        self.assertEqual(self.pipeline.latest["V04"]["admission"], "volume_guard")
        self.assertEqual(self.pipeline.references.cells, {})

    def test_gradual_poisoning_is_stopped_by_pinned_guard(self):
        self.tick(5)
        self.tick(10)
        cell = self.pipeline.references.cells["global", 5]
        anchor = cell.anchor
        for i, t in enumerate(range(15, 120, 5), start=11):
            self.collector.variants["V04"] = {"pps": i}
            self.tick(t)
        self.assertIs(cell.anchor, anchor)
        self.assertEqual(self.pipeline.latest["V04"]["admission"], "pinned_reference_guard")
        self.assertTrue(all(row.raw[0] <= 22 for row in cell.rows))

    def test_context_change_departure_and_security_cooldown(self):
        self.tick(5)
        self.tick(10)
        self.collector.vehicles["V01"].motion = motion(region="east", rsu="RSU-2")
        self.tick(12)
        self.tick(15)
        self.assertEqual(self.pipeline.latest["V01"]["reference_reason"], "context_transition")
        self.assertEqual(self.pipeline.latest["V01"]["admission"], "unstable_context")
        self.tick(20)
        self.assertEqual(self.pipeline.latest["V01"]["admission"], "admission_delay")
        self.pipeline.flag(22, "V01")
        self.collector.vehicles["V01"].since = None
        self.tick(23)
        self.assertNotIn("V01", self.pipeline.latest)
        self.collector.vehicles["V01"].since = 24
        self.tick(24)
        self.tick(25)
        self.assertEqual(self.pipeline.latest["V01"]["admission"], "recent_security_evidence")


class PreprocessingIntegrationTests(unittest.TestCase):
    def test_static_drop_is_observed_and_reset_keeps_opt_in(self):
        sim = SimEngine(traffic_windows=WindowLengths(), baseline_settings=BaselineSettings())
        sim.upsert_rule({"source": "V07", "action": "DROP"})
        sim.t = .25
        self.assertFalse(sim._send("V07", "V02", "TELEMETRY", 100))
        self.assertEqual(sim.traffic_preprocessing._states["V07"].last_alarm, .25)
        sim.reset()
        self.assertIsNone(sim.preprocessed_traffic("V07"))
        self.assertEqual(sim.traffic_preprocessing.references.cells, {})
        self.assertEqual(sim.traffic_preprocessing.seconds, 5)
        with self.assertRaisesRegex(ValueError, "requires traffic windows"):
            SimEngine(baseline_settings=BaselineSettings())

    def test_legacy_and_adaptive_replays_are_identical_with_preprocessing(self):
        for trust_mode in ("legacy", "adaptive"):
            results = []
            for mode in (0, 1, 2):
                sim = SimEngine(seed=14, mobility_model="legacy" if trust_mode == "legacy" else "lane_v2",
                                traffic_windows=WindowLengths() if mode else None,
                                baseline_settings=BaselineSettings() if mode == 2 else None)
                if trust_mode == "adaptive":
                    sim.set_config({"trust_mode": trust_mode})
                sim.set_scenario("combined")
                stages = []
                for _ in range(600):
                    sim.step(.1)
                    stage = sim.vehicles["V07"].m2_stage
                    if not stages or stage != stages[-1]:
                        stages.append(stage)
                results.append((sim.status(), sim.simulation_report(), stages))
                if mode == 2:
                    self.assertIsNotNone(sim.preprocessed_traffic("V07"))
                    self.assertIsNotNone(sim.traffic_preprocessing.references.cells.get(("global", 5)))
            self.assertEqual(results[0], results[1])
            self.assertEqual(results[0], results[2])
            self.assertEqual(results[0][2][:3], ["NORMAL", "METER", "BLOCK"])
