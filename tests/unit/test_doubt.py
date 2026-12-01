from dataclasses import FrozenInstanceError, replace
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.security.doubt.models import DoubtSettings, FamilyScore
from backend.security.doubt.score import aggregate, traffic_score
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.windows import WindowLengths


M2_OPTIONS = dict(traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(),
                  evidence_settings=EvidenceSettings())
ALLOW_GLOBAL = DoubtSettings(m2_reference_scopes=("local", "regional", "global"))


def report(sim, time, *, vehicle="V07", claimed_id=None, speed=12.0):
    return sim.receive_safety_message(vehicle, json.dumps(dict(
        vehicle_id=claimed_id or vehicle, timestamp=time, x=100, y=210, speed=speed,
    )).encode())


class DoubtCalculationTests(unittest.TestCase):
    def test_support_combinations_and_measured_zero(self):
        for scores, expected in (
            ((.75, .25), (.75, .5, (.5, .5), 0)),
            ((.75, None), (.75, .75, (.375, .875), .5)),
            ((None, .25), (.25, .25, (.125, .625), .5)),
            ((None, None), (None, None, (0, 1), 1)),
            ((None, 0), (0, 0, (0, .5), .5)),
        ):
            with self.subTest(scores=scores):
                self.assertEqual(aggregate(*(FamilyScore(score, ()) for score in scores)), expected)

    @classmethod
    def setUpClass(cls):
        sim = SimEngine(**M2_OPTIONS, doubt_settings=ALLOW_GLOBAL)
        for _ in range(200):
            sim.step(.1)
        cls.sample = sim.latest_doubt("V07").traffic_evidence

    def test_traffic_family_uses_only_the_positive_volume_maximum(self):
        values = {"outgoing_pps": .25, "outgoing_Bps": .75}
        features = tuple(replace(field, deviation=values.get(field.name, 1),
                                 standardized=1000, preprocessed=500)
                         for field in self.sample.features)
        sample = replace(self.sample, features=features, m2_state="BLOCK",
                         heuristic_codes=("UNUSUAL_BURSTINESS", "ELEVATED_BYTE_RATE"))
        self.assertEqual(traffic_score(sample, "available", 5, 180, ALLOW_GLOBAL).score, .75)
        lower = replace(sample, features=tuple(replace(field, deviation=-.25) for field in features))
        self.assertEqual(traffic_score(lower, "available", 5, 180, ALLOW_GLOBAL).score, 0)

    def test_traffic_quality_context_reference_and_feature_gates(self):
        sample = self.sample
        for record, status, age, settings, reason in (
            (sample, "context_transition", 5, ALLOW_GLOBAL, "CONTEXT_TRANSITION"),
            (sample, "available", 181, ALLOW_GLOBAL, "STALE_REFERENCE"),
            (sample, "available", 5, DoubtSettings(), "REFERENCE_SCOPE_EXCLUDED"),
            (replace(sample, quality=replace(sample.quality, coverage=.99)), "available", 5,
             ALLOW_GLOBAL, "INELIGIBLE_TRAFFIC_COVERAGE"),
            (replace(sample, quality=replace(sample.quality, truncated=True)), "available", 5,
             ALLOW_GLOBAL, "INELIGIBLE_TRAFFIC_COVERAGE"),
            (replace(sample, quality=replace(sample.quality, baseline_available=False),
                     reason_codes=("INSUFFICIENT_BASELINE",)), "available", None,
             ALLOW_GLOBAL, "INSUFFICIENT_BASELINE"),
            (replace(sample, features=tuple(replace(field, deviation=None)
                                            if field.name == "outgoing_Bps" else field
                                            for field in sample.features)), "available", 5,
             ALLOW_GLOBAL, "INSUFFICIENT_VOLUME_SUPPORT"),
        ):
            with self.subTest(reason=reason):
                score = traffic_score(record, status, age, 180, settings)
                self.assertFalse(score.usable)
                self.assertIn(reason, score.reason_codes)

    def test_settings_validate_scope_retention_and_timing(self):
        for settings in (dict(physical_max_age=float("nan")), dict(physical_capacity=2, min_comparable_checks=3),
                         dict(m2_reference_scopes=("global", "global")), dict(evaluation_interval=0),
                         dict(m2_min_coverage=True)):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                DoubtSettings(**settings)


class DoubtEngineTests(unittest.TestCase):
    def test_first_observation_then_distinct_comparable_checks_in_both_modes(self):
        for mode in ("legacy", "adaptive"):
            with self.subTest(mode=mode):
                sim = SimEngine(doubt_settings=DoubtSettings())
                sim.set_config({"trust_mode": mode})
                self.assertIsNone(sim.latest_doubt("V07").behavioral_doubt)
                for time in (.5, 1, 1.5):
                    sim.t = time
                    self.assertTrue(report(sim, time).consistent)
                    result = sim.latest_doubt("V07")
                    self.assertEqual(result.m3.score, 0 if time == 1.5 else None)
                    self.assertEqual(result.m2.reason_codes, ("COLLECTION_DISABLED",))
                    if time == .5:
                        self.assertEqual(result.physical_diagnostic.kind, "FIRST_PHYSICAL_OBSERVATION")
                self.assertEqual(result.evidence_gap, .5)
                self.assertEqual(result.sensitivity_interval, (0, .5))
                with self.assertRaises(FrozenInstanceError):
                    result.m3.score = 1

    def test_absolute_violation_duplicate_late_rejected_and_stale_checks(self):
        for mode in ("legacy", "adaptive"):
            with self.subTest(mode=mode):
                sim = SimEngine(doubt_settings=DoubtSettings())
                sim.set_config({"trust_mode": mode})
                sim.t = 1
                self.assertFalse(report(sim, 1, speed=80).consistent)
                result = sim.latest_doubt("V07")
                self.assertEqual(result.behavioral_doubt, .8)
                self.assertEqual(result.physical_observations[0].kind, "ABSOLUTE_PHYSICAL_VIOLATION")
                for timestamp, claimed_id, kind in (
                    (1, None, "DUPLICATE_REPORT"), (.8, None, "OLDER_REPORT"),
                    (2, None, "INVALID_TIMESTAMP"), (1, "V01", "IDENTITY_REJECTED"),
                ):
                    report(sim, timestamp, claimed_id=claimed_id, speed=80)
                    current = sim.latest_doubt("V07")
                    self.assertEqual(current.physical_observations, result.physical_observations)
                    self.assertEqual(current.physical_diagnostic.kind, kind)
                sim.t = 6.1
                expired = sim.latest_doubt("V07")
                self.assertIsNone(expired.m3.score)
                self.assertIn("STALE_PHYSICAL_OBSERVATIONS", expired.m3.reason_codes)

    def test_physical_retention_and_policy_censoring(self):
        sim = SimEngine(doubt_settings=DoubtSettings(physical_capacity=3))
        for i in range(1, 11):
            sim.t = i / 10
            report(sim, sim.t)
        snapshot = sim.latest_doubt("V07")
        self.assertEqual(tuple(item.report_time for item in snapshot.physical_observations), (.8, .9, 1))
        self.assertEqual(snapshot.m3.score, 0)
        sim.upsert_rule({"source": "V07", "traffic": "SAFETY", "action": "DROP"})
        sim._send_safety(sim.vehicles["V07"], False)
        censored = sim.latest_doubt("V07")
        self.assertEqual(censored.physical_observations, snapshot.physical_observations)
        self.assertIn("POLICY_CENSORED", censored.m3.reason_codes)
        sim.t = 6.1
        sim._send_safety(sim.vehicles["V07"], False)
        self.assertIsNone(sim.latest_doubt("V07").m3.score)

    def test_handover_keeps_physical_episode_but_invalidates_traffic(self):
        sim = SimEngine(**M2_OPTIONS, doubt_settings=ALLOW_GLOBAL)
        for _ in range(200):
            sim.step(.1)
        original = sim.latest_doubt("V07")
        self.assertTrue(original.m2.usable and original.m3.usable)
        rsu = next(item for item in sim.rsus if item["id"] != original.rsu)
        positions = {"V07": dict(x=rsu["x"], y=rsu["y"], angle=0, speed=20)}
        sim.mobility_mode = "sumo"
        sim.sumo_bridge = SimpleNamespace(step=lambda dt: positions)
        sim.step(.1)
        handed_over = sim.latest_doubt("V07")
        self.assertEqual(handed_over.rsu, rsu["id"])
        self.assertEqual(handed_over.presence_episode, original.presence_episode)
        self.assertIn("CONTEXT_TRANSITION", handed_over.m2.reason_codes)
        self.assertEqual(handed_over.m3.score, original.m3.score)

        position = positions.pop("V07")
        sim.step(.1)
        self.assertIsNone(sim.latest_doubt("V07"))
        positions["V07"] = position
        sim.step(.1)
        returned = sim.latest_doubt("V07")
        self.assertNotEqual(returned.presence_episode, original.presence_episode)
        self.assertIsNone(returned.behavioral_doubt)
        report(sim, sim.t - .2)
        self.assertIn("PRIOR_PRESENCE_REPORT", sim.latest_doubt("V07").m3.reason_codes)

    def test_disconnect_reconnect_pause_and_reset(self):
        sim = SimEngine(**M2_OPTIONS, doubt_settings=ALLOW_GLOBAL)
        for _ in range(200):
            sim.step(.1)
        vehicle = sim.vehicles["V07"]
        position = {key: getattr(vehicle, key) for key in ("x", "y", "angle", "speed")}
        before = sim.latest_doubt("V07")
        self.assertTrue(before.m2.usable and before.m3.usable)

        def fail(_):
            raise ConnectionError("test disconnect")

        sim.mobility_mode = "sumo"
        sim.sumo_bridge = SimpleNamespace(step=fail, close=lambda: None)
        sim.step(.1)
        self.assertEqual(sim.latest_doubt("V07"), before)
        with patch("backend.mobility.sumo.SumoBridge", return_value=SimpleNamespace(
                start=lambda: None, step=lambda dt: {"V07": position}, close=lambda: None)):
            sim.set_mobility_mode("sumo")
        sim.step(.1)
        reconnected = sim.latest_doubt("V07")
        self.assertEqual(reconnected.evaluated_at, before.evaluated_at)
        self.assertEqual(reconnected.presence_episode, before.presence_episode)
        self.assertEqual(reconnected.physical_observations, before.physical_observations)
        self.assertEqual(reconnected.m2.reason_codes, ("RECONNECT_CONTEXT_PENDING",))
        sim.set_running(True)
        sim.step(.1)
        self.assertNotIn("RECONNECT_CONTEXT_PENDING", sim.latest_doubt("V07").m2.reason_codes)
        sim.set_mobility_mode("builtin")
        switched = sim.latest_doubt("V07")
        self.assertGreater(switched.run_id, before.run_id)
        self.assertIsNone(switched.behavioral_doubt)
        sim.reset()
        self.assertGreater(sim.latest_doubt("V07").run_id, switched.run_id)
        self.assertEqual(sim.latest_doubt("V07").evidence_gap, 1)

    def test_scoring_does_not_read_simulator_ground_truth(self):
        sim = SimEngine(**M2_OPTIONS, doubt_settings=ALLOW_GLOBAL)
        for _ in range(200):
            sim.step(.1)
        before = sim.latest_doubt("V07")
        for scenario, attacker in (("combined", "V07"), ("normal", "V01")):
            sim.set_scenario(scenario, attacker)
            # Evaluate directly to avoid using the same-time scheduled result.
            self.assertEqual(sim._evaluate_doubt(sim.vehicles["V07"]), before)

    def test_enabled_and_disabled_security_replays_match(self):
        for mode in ("legacy", "adaptive"):
            with self.subTest(mode=mode):
                options = dict(M2_OPTIONS, mobility_model="legacy" if mode == "legacy" else "lane_v2")
                disabled, enabled = SimEngine(**options), SimEngine(**options, doubt_settings=ALLOW_GLOBAL)
                for sim in (disabled, enabled):
                    if mode == "adaptive":
                        sim.set_config({"trust_mode": mode})
                for tick in range(600):
                    if tick == 200:
                        for sim in (disabled, enabled):
                            sim.set_scenario("combined")
                    for sim in (disabled, enabled):
                        sim.step(.1)
                    if tick % 30 == 29:
                        enabled.latest_doubt("V07")
                        self.assertEqual(disabled.status(), enabled.status())
                self.assertEqual(disabled.simulation_report(), enabled.simulation_report())
                self.assertEqual(disabled.outcomes, enabled.outcomes)
                self.assertEqual(disabled.rng.getstate(), enabled.rng.getstate())
                self.assertEqual(disabled.visual_rng.getstate(), enabled.visual_rng.getstate())
                self.assertEqual(disabled.latest_traffic_evidence("V07"), enabled.latest_traffic_evidence("V07"))
                self.assertIsNone(disabled.latest_doubt("V07"))
