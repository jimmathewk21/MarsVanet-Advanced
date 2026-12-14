from unittest import TestCase

from backend.core.engine import SimEngine
from research.experiments.stage6_causal import physical, semantic


class CausalExperimentTests(TestCase):
    def test_static_ablation_applies_only_to_the_isolated_data_workload(self):
        static = physical(81, "adaptive", "combined", 6, (True, False, False), known_rule=True)
        baseline = physical(81, "adaptive", "combined", 6, (False, False, False), known_rule=True)
        isolated = static["traffic"]["incident"]
        control = baseline["traffic"]["incident"]
        self.assertEqual(isolated["flood_m1_static_drop"], isolated["flood_sent"])
        self.assertGreater(control["flood_delivered"], 0)
        self.assertEqual(isolated["safety_delivered"], control["safety_delivered"])
        self.assertFalse(SimEngine().rules[0]["enabled"])

    def test_semantic_controls_preserve_transport_and_real_critical_handoff(self):
        full = semantic(81, "active", "full")
        advisory = semantic(81, "active", "no_consumer")
        transport = semantic(81, "active", "transport")
        self.assertEqual(advisory["scheduled"]["admitted"], 1)
        self.assertEqual(advisory["pending"], 1)
        self.assertEqual(transport["scheduled"], {})
        self.assertEqual(advisory["counts"], transport["counts"])
        self.assertEqual(advisory["outcomes"], [])
        self.assertEqual(full["outcomes"], [("critical_claim", "CORROBORATED")])
        self.assertGreater(full["counts"]["application_delivered_bytes"], advisory["counts"]["application_delivered_bytes"])
