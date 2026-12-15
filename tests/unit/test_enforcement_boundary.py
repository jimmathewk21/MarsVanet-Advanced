from dataclasses import replace
import unittest
from unittest.mock import Mock

from backend.security.enforcement import (
    ActionBoundary, ActionRequest, ActionResult, Meter, ObservationRef, decide,
)


class EnforcementBoundaryTest(unittest.TestCase):
    def setUp(self):
        self.boundary = ActionBoundary("controller", 1, "subject")
        self.request = ActionRequest(ObservationRef("controller", 1, 6, 8.0),
                                     "subject", "DROP", "rule-a", 12.0)

    def test_conflicting_policies_preserve_precedence_and_independent_meters(self):
        meters = (Meter("m2-meter", "m2", 500, 10.0), Meter("m3-meter", "m3", 100))
        for rule, block, expected in (
            ({"id": "static", "action": "DROP"}, "m2-block", ("DROP", "static", None)),
            ({"id": "static", "action": "ALLOW"}, "m2-block", ("DROP", "m2-block", 11.0)),
            ({"id": "static", "action": "ALLOW"}, None, ("METER", "m3-meter", 10.0)),
        ):
            decision = decide(rule, meters, block, 11.0, safety=False, static_disabled=False)
            self.assertEqual((decision.action, decision.rule_id, decision.expires_at), expected)
            self.assertEqual(decision.meters, meters)

    def test_backend_receipt_is_not_independent_confirmation(self):
        adapter = Mock(return_value=ActionResult("ACCEPTED", 9.1))
        self.assertEqual(self.boundary.submit(self.request, 9.0, adapter).status, "ACCEPTED")
        self.assertEqual(self.boundary.submit(self.request, 9.0, adapter).reason, "STALE_OR_DUPLICATE")
        adapter.assert_called_once_with(self.request)
        next_request = replace(self.request, evidence=replace(self.request.evidence, sequence=7))
        adapter.return_value = ActionResult("CONFIRMED", 9.2)
        self.assertEqual(self.boundary.submit(next_request, 9.1, adapter).reason, "INVALID_RECEIPT")

    def test_invalid_requests_never_reach_adapter(self):
        adapter = Mock()
        cases = (
            (replace(self.request, evidence=replace(self.request.evidence, generation=0)), 9, "SCOPE"),
            (replace(self.request, evidence=replace(self.request.evidence, producer="vehicle")), 9, "SCOPE"),
            (replace(self.request, target="other-subject"), 9, "SCOPE"),
            (replace(self.request, evidence=replace(self.request.evidence, observed_at=float("nan"))),
             9, "INVALID_OBSERVATION"),
            (self.request, 12, "EXPIRED"),
            (replace(self.request, action="REDIRECT"), 9, "UNSUPPORTED_ACTION"),
            (replace(self.request, action="METER"), 9, "INVALID_ACTION"),
        )
        for request, now, reason in cases:
            with self.subTest(reason=reason):
                boundary = ActionBoundary("controller", 1, "subject")
                self.assertEqual(boundary.submit(request, now, adapter).reason, reason)
        adapter.assert_not_called()

    def test_untyped_request_and_boolean_generation_cannot_actuate(self):
        adapter = Mock(return_value=ActionResult("APPLIED", 9.1))
        for request in ({}, replace(self.request, evidence=None),
                        replace(self.request, evidence=replace(self.request.evidence, generation=True))):
            self.assertEqual(self.boundary.submit(request, 9., adapter).status, "REJECTED")
        adapter.assert_not_called()
        self.assertEqual(self.boundary.submit(self.request, 9., adapter).status, "APPLIED")

    def test_failed_unavailable_and_late_results(self):
        for adapter, expected in (
            (None, "UNAVAILABLE"),
            (Mock(side_effect=OSError("private transport detail")), "FAILED"),
            (Mock(return_value=ActionResult("APPLIED", 12.0)), "FAILED"),
            (Mock(return_value=ActionResult("APPLIED", 9.1)), "APPLIED"),
        ):
            boundary = ActionBoundary("controller", 1, "subject")
            self.assertEqual(boundary.submit(self.request, 9.0, adapter).status, expected)
