from unittest import TestCase

from backend.core.engine import SimEngine
from backend.security.m4.ingress import ApplicationSettings
from research.experiments.stage6_thresholds import TRANSFERS, expected_offset, inside
from research.experiments.stage6_witnesses import assess, build_cases
from tests.unit.test_m4_evidence_collection import issue_claim


class ThresholdAndWitnessTests(TestCase):
    def test_offline_schedule_is_half_open_and_service_is_separate(self):
        self.assertEqual(expected_offset("mild_recurrence", 10.), 7.)
        self.assertEqual(expected_offset("mild_recurrence", 12.), 0.)
        self.assertEqual(expected_offset("intermittent", 125.), 12.)
        self.assertEqual(expected_offset("intermittent", 129.), 0.)
        self.assertTrue(inside(50., TRANSFERS))
        self.assertFalse(inside(70., TRANSFERS))
        self.assertTrue(inside(154., TRANSFERS))

    def test_indistinguishable_reports_and_coordinated_provenance_controls(self):
        sim = SimEngine(application_settings=ApplicationSettings())
        sim.set_config({"loss_probability": 0.})
        claim = issue_claim(sim)
        cases = build_cases()

        def evaluate(name, mode):
            fixture = cases[name]
            return assess(claim, fixture.matches, fixture.annotations, mode)

        for mode in ("grouped", "attested_installations", "trust_high", "trust_low"):
            self.assertEqual(evaluate("true_two_unannotated", mode),
                             evaluate("false_pair_unlinked", mode))
        linked, result = evaluate("false_pair_shared", "grouped")
        self.assertEqual(linked.counts.groups, 1)
        self.assertEqual(result, "INCONCLUSIVE_INSUFFICIENT")
        relayed, _ = evaluate("false_relays_of_one_capture", "grouped")
        self.assertEqual(relayed.counts.distinct_roots, 1)
        self.assertEqual(evaluate("false_pair_unlinked", "attested_installations")[1], "WITHHELD_UNATTESTED")
        self.assertEqual(evaluate("true_two_attested", "attested_installations")[1], "CORROBORATED")
        for mode in ("quorum_three", "attested_installations"):
            self.assertEqual(evaluate("false_three_separate_installations", mode)[1], "CORROBORATED")
