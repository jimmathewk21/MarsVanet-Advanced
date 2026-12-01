"""Stage 2C internal evidence and regression parity."""
from dataclasses import FrozenInstanceError
import unittest

from backend.core.engine import SimEngine
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings, EVIDENCE_SCHEMA, evidence_from_reading
from backend.security.m2_traffic.preprocessing import SCHEMA, transform
from backend.security.m2_traffic.windows import WindowLengths
from tests.unit.test_traffic_preprocessing import fit_bank, motion, obs


def reading(observation, bank, *, coverage=5):
    return dict(transform(observation, bank), observed_seconds=coverage)


class EvidenceTests(unittest.TestCase):
    def test_schema_quality_missingness_and_immutable_values(self):
        bank = fit_bank()
        source = reading(obs("V07", 10, 0, incoming=None), bank)
        item = evidence_from_reading("m2-0-1", source, "NORMAL", EvidenceSettings())
        self.assertEqual((item.evidence_schema, item.feature_schema), (EVIDENCE_SCHEMA, SCHEMA))
        self.assertEqual((item.window_start, item.window_end, item.window_seconds), (5, 10, 5))
        self.assertEqual(item.baseline.sample_count, 3)
        self.assertEqual(item.baseline.distinct_vehicles, 3)
        self.assertEqual(item.baseline.age_seconds, 5)
        values = {v.name: v for v in item.features}
        self.assertEqual(values["outgoing_pps"].raw, 0)
        self.assertFalse(values["outgoing_pps"].missing)
        self.assertIsNone(values["incoming_pps"].preprocessed)
        self.assertIn("incoming_pps", item.quality.missing_features)
        with self.assertRaises(FrozenInstanceError):
            values["outgoing_pps"].raw = 99
        with self.assertRaises(FrozenInstanceError):
            item.context.region = "other"
        source["features"]["outgoing_pps"]["raw"] = 10
        self.assertEqual(values["outgoing_pps"].raw, 0)

    def test_scope_age_and_heuristic_codes(self):
        bank = fit_bank()
        sample = obs("V07", 10, 27, context=motion(region="east"))
        report = reading(sample, bank)
        item = evidence_from_reading("m2-0-1", report, "METER", EvidenceSettings(.5))
        self.assertEqual(item.baseline.scope, "global")
        self.assertIn("GLOBAL_BASELINE_FALLBACK", item.reason_codes)
        self.assertIn("ELEVATED_PACKET_RATE", item.heuristic_codes)
        strict = evidence_from_reading("m2-0-1", report, "METER", EvidenceSettings(1))
        self.assertNotIn("ELEVATED_PACKET_RATE", strict.heuristic_codes)
        stale = evidence_from_reading("m2-0-2", reading(obs("V07", 186), bank), "NORMAL", EvidenceSettings())
        self.assertIn("STALE_REFERENCE", stale.reason_codes)
        self.assertIsNone(stale.baseline.sample_count)
        self.assertFalse(stale.heuristic_codes)
        for quality, code in (("warming_up", "COLD_START"), ("truncated", "TRUNCATED_WINDOW")):
            partial = reading(obs("V07", 2, quality=quality), bank, coverage=2)
            item = evidence_from_reading("m2-0-3", partial, "NORMAL", EvidenceSettings())
            self.assertIn(code, item.reason_codes)
            self.assertEqual(item.quality.coverage, .4)
            self.assertFalse(item.quality.valid)
            self.assertFalse(item.heuristic_codes)

    def test_lifecycle_reset_context_and_retention(self):
        sim = SimEngine(traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(),
                        evidence_settings=EvidenceSettings())
        self.assertIsNone(sim.latest_traffic_evidence("V07"))
        for _ in range(50):
            sim.step(.1)
        first = sim.latest_traffic_evidence("V07")
        self.assertIsNotNone(first)
        self.assertIsNone(sim.latest_traffic_evidence("V07", "short"))
        self.assertIsNone(sim.traffic_evidence.latest("V07", "medium", first.time+5.1))
        source = sim.vehicles["V07"]
        source.rsu = "RSU-2" if source.rsu != "RSU-2" else "RSU-1"
        self.assertIsNone(sim.latest_traffic_evidence("V07"))
        # Process the association update before returning to the original RSU.
        sim._collect_traffic_motion()
        sim.traffic_evidence.tick(sim.traffic_features, sim.traffic_preprocessing,
                                  sim.vehicles, sampled=False, m2_enabled=True)
        source.rsu = first.context.rsu
        self.assertIsNone(sim.latest_traffic_evidence("V07"))
        for _ in range(50):
            sim.step(.1)
        self.assertLessEqual(len(sim.traffic_evidence._latest), 12)
        source.mobility_active = False
        sim._collect_traffic_motion()
        sim.traffic_evidence.tick(sim.traffic_features, sim.traffic_preprocessing,
                                  sim.vehicles, sampled=False, m2_enabled=True)
        self.assertIsNone(sim.latest_traffic_evidence("V07"))
        source.mobility_active = True
        self.assertIsNone(sim.latest_traffic_evidence("V07"))
        sim.reset()
        self.assertIsNone(sim.latest_traffic_evidence("V07"))
        for _ in range(50):
            sim.step(.1)
        self.assertNotEqual(sim.latest_traffic_evidence("V07").evidence_id, first.evidence_id)

    def test_legacy_and_adaptive_keep_existing_status_reports_and_transitions(self):
        for trust_mode in ("legacy", "adaptive"):
            results = []
            for enabled in (False, True):
                kwargs = dict(traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(),
                              evidence_settings=EvidenceSettings()) if enabled else {}
                sim = SimEngine(seed=14, mobility_model="legacy" if trust_mode == "legacy" else "lane_v2",
                                **kwargs)
                if trust_mode == "adaptive":
                    sim.set_config({"trust_mode": "adaptive"})
                sim.set_scenario("combined")
                stages = []
                for _ in range(600):
                    sim.step(.1)
                    stage = sim.vehicles["V07"].m2_stage
                    if not stages or stage != stages[-1]:
                        stages.append(stage)
                results.append((sim.status(), sim.simulation_report(), stages))
                self.assertEqual(sim.latest_traffic_evidence("V07") is not None, enabled)
            self.assertEqual(*results)
            self.assertEqual(results[0][2][:3], ["NORMAL", "METER", "BLOCK"])
