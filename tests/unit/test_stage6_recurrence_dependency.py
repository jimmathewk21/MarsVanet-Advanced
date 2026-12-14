from unittest import TestCase

from backend.core.engine import SimEngine
from backend.security.m4.ingress import ApplicationSettings
from backend.security.stage5.evidence import Settings
from research.experiments.stage6_dependency import dependency_gate, regional_case, witness_cases
from research.experiments.stage6_recurrence import RecoveryWatch, probe
from research.experiments.stage6_witnesses import assess
from tests.unit.test_m4_evidence_collection import issue_claim


class RecurrenceDependencyTests(TestCase):
    def test_intermittent_recurrence_uses_eligible_pass_and_sufficient_support(self):
        rows = probe()
        self.assertEqual(rows["intermittent_invalid"]["samples"][-1]["recurrence"], 0.)
        self.assertTrue(rows["intermittent_invalid"]["samples"][-1]["watch"])
        self.assertFalse(rows["adjacent_invalid"]["samples"][-1]["watch"])
        self.assertFalse(rows["too_little_support"]["samples"][-1]["watch"])
        self.assertGreater(rows["adjacent_invalid"]["samples"][-1]["recurrence"], 0.)

    def test_missing_breaks_clean_time_and_expiry_only_removes_experimental_hold(self):
        settings = Settings()
        watch = RecoveryWatch()
        for stamp, valid in ((1., False), (2., True), (3., False)):
            watch.update(stamp, valid, True, settings)
        self.assertTrue(watch.update(4., True, True, settings))
        watch.missing()
        self.assertTrue(watch.update(8., True, True, settings))
        self.assertFalse(watch.update(13., True, True, settings))
        self.assertFalse(watch.update(34., True, True, settings))
        self.assertFalse(watch.recurrent)

    def test_shared_condition_and_hidden_coordination_are_distinct(self):
        sim = SimEngine(application_settings=ApplicationSettings())
        sim.set_config({"loss_probability": 0})
        claim = issue_claim(sim)
        cases = witness_cases()
        for name, expected in (("false_shared_condition", "UNRESOLVED_DEPENDENCY"),
                               ("genuine_unknown", "UNRESOLVED_DEPENDENCY"),
                               ("false_hidden_coordination", "CORROBORATED")):
            fixture, domains = cases[name]
            result, baseline = assess(claim, fixture.matches, fixture.annotations, "grouped")
            self.assertEqual(baseline, "CORROBORATED")
            self.assertEqual(dependency_gate(result, domains), expected)

    def test_regional_coverage_distinguishes_zero_unknown_and_stale(self):
        known = regional_case(True, True)
        self.assertEqual(known["admissions"], [True]*3)
        self.assertGreater(known["fresh"]["attack_recurrence"], .6)
        self.assertIsNone(known["stale"]["attack_rate_per_1000_vehicle_hours"])
        self.assertIsNone(regional_case(False, True)["fresh"]["attack_rate_per_1000_vehicle_hours"])
        self.assertEqual(regional_case(True, False)["fresh"]["attack_rate_per_1000_vehicle_hours"], 0.)
