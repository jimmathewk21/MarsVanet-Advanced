from copy import deepcopy
from unittest import TestCase

from backend.security.stage5.evidence import Settings
from backend.security.stage5.region import Incident
from research.experiments.stage6_joint import SETTINGS, assessment
from research.experiments.stage6_regional import Coverage, RegionalBetaStudy, compare_coverage


def incident(key, ts):
    return Incident("west", f"event-{key}", ts, .6,
                    (("a", f"{key}-a", "a"), ("b", f"{key}-b", "b")), "independent-attack-fixture")


class RegionalBetaFollowupTests(TestCase):
    def test_zero_needs_coverage_and_admissions_need_independent_attack_basis(self):
        study = RegionalBetaStudy(Settings(), (("audit", "west"),))
        study.accrue({"west": 24}, 5., 5.)
        study.publish(5.)
        self.assertIsNone(study.results["west"].attack_rate_per_1000_vehicle_hours)
        study.accrue({"west": 24}, 15., 10., coverage={"west": Coverage(24, 24, 18.)})
        study.publish(15.)
        zero = study.results["west"]
        self.assertEqual(zero.attack_rate_per_1000_vehicle_hours, 0.)
        self.assertIsNone(zero.mean_attack_severity)
        event = incident(1, 15.)
        self.assertFalse(study.admit("audit", event, 15.))
        self.assertFalse(study.admit("unscoped", event, 15., attack_adjudicated=True))
        self.assertTrue(study.admit("audit", event, 15., attack_adjudicated=True))
        self.assertFalse(study.admit("audit", event, 15., attack_adjudicated=True))
        study.accrue({"west": 24}, 16., 1.)
        self.assertEqual(study.cells["west"].incidents, 0.)
        study.accrue({"west": 24}, 17., 1.)
        self.assertGreater(study.cells["west"].incidents, 0.)
        for i, now in enumerate((18., 19.), 2):
            self.assertTrue(study.admit("audit", incident(i, now), now, attack_adjudicated=True))
        study.accrue({"west": 24}, 22., 5., coverage={"west": Coverage(24, 20, 15.)})
        study.publish(22.)
        row = study.results["west"]
        self.assertEqual(row.reason, "AVAILABLE")
        self.assertAlmostEqual(row.mean_attack_severity, .6)
        self.assertAlmostEqual(row.behavioral_stability, .75)
        self.assertGreater(row.attack_recurrence, .5)
        placement = compare_coverage(.10, .40, row)
        self.assertAlmostEqual(placement["coverage_gate"], .06)
        self.assertGreater(placement["coverage_weight"], placement["coverage_gate"])
        study.accrue({"west": 24}, 30., 8.)
        study.publish(30.)
        stale = study.results["west"]
        self.assertIsNone(stale.attack_rate_per_1000_vehicle_hours)
        self.assertEqual(compare_coverage(.1, .4, stale)["status"], "DETERMINISTIC_FALLBACK")

    def test_coverage_contract_and_frozen_regional_publications(self):
        study = RegionalBetaStudy(Settings(), ())
        with self.assertRaises(ValueError):
            study.accrue({"west": 2}, 1., 1., coverage={"west": Coverage(3, 2, 1.)})
        with self.assertRaises(ValueError):
            study.publish(1.)
        self.assertFalse(study.results)


class JointFollowupTests(TestCase):
    def test_safety_and_legitimate_constraints_override_higher_denial(self):
        counts = dict(safety_offered=99, safety_delivered=98, legitimate_bytes=200,
                      clean_mitigation_ticks=0, recovery_meter_ticks=1, protocol_bytes=0, tp=12)
        baseline = dict(counts=counts, denial=.50, cpu_seconds=.8, first_mitigation_seconds=.5,
                        release_seconds=.2, tick_latency_us={"p99": 2000}, scoped_availability_us={"p99": 100})
        trial = deepcopy(baseline)
        trial["denial"] = .55
        self.assertEqual(assessment([baseline], [trial])["failures"], [])
        trial["counts"]["safety_delivered"] -= 1
        trial["counts"]["legitimate_bytes"] -= 2
        self.assertEqual(assessment([baseline], [trial])["failures"], ["LEGITIMATE_BYTES", "SAFETY"])
        self.assertEqual(len(SETTINGS), 9)
