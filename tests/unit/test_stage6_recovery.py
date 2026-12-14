from unittest import TestCase

from research.experiments.stage6_recovery import release


class RecoveryWindowTests(TestCase):
    def test_reports_release_and_later_reactivation_independently(self):
        trace = [(19., "DROP", 100, "SEVERE"), (25., "NONE", 200, "HEAVY"),
                 (60., "NONE", None, "OBSERVED"), (70., "NONE", 500, "LIGHT")]
        self.assertEqual(release(trace, 1, "NONE"), dict(first_release_after_cessation_s=5.,
                                                       reactivation_after_cessation_s=[], active_at_end=False))
        self.assertEqual(release(trace, 2, None), dict(first_release_after_cessation_s=40.,
                                                     reactivation_after_cessation_s=[50.], active_at_end=True))

    def test_active_at_end_remains_censored(self):
        trace = [(8., "NONE", 100, "SEVERE"), (30., "NONE", 200, "HEAVY")]
        self.assertEqual(release(trace, 2, None), dict(first_release_after_cessation_s=None,
                                                     reactivation_after_cessation_s=[], active_at_end=True))
