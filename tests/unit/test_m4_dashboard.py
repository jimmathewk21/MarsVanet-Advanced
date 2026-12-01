from dataclasses import replace
import json
from unittest import TestCase
from unittest.mock import patch

from backend.api.m4_dashboard import (CLAIM_LIMIT, EVIDENCE_LIMIT, GROUP_LIMIT, RECENT_LIMIT,
                                      capture_dashboard, dashboard_view)
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.windows import WindowLengths
from research.synthetic_m4.scenarios import SCENARIOS, begin_scenario
from tests.unit.test_m4_live_verification import make_live
from tests.unit.test_m4_messages import message, wire

EXPECTED = {
    "passive": "CORROBORATED", "active": "CORROBORATED", "checked_clear": "CONTRADICTED",
    "low_doubt": "CONTRADICTED", "shared_lineage": "INCONCLUSIVE_INSUFFICIENT",
    "independent_false": "CORROBORATED", "visibility": "INCONCLUSIVE_INSUFFICIENT",
    "conflict": "INCONCLUSIVE_CONFLICT", "clearance": "INCONCLUSIVE_INSUFFICIENT",
    "capacity": "INCONCLUSIVE_INSUFFICIENT",
}


def fixture(name, *, truth_id="offline-obstruction"):
    traffic = (dict(traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(),
                    evidence_settings=EvidenceSettings()) if name == "low_doubt" else {})
    sim = make_live(**traffic)
    if name == "capacity":
        sim.set_config({"rsu_backhaul_mbps": .25})
    return sim, begin_scenario(sim, name, truth_id=truth_id)


def advance(sim, scenario, steps, *, poll=False):
    for _ in range(steps):
        sim.step(.1)
        scenario.advance(sim)
        if poll:
            with sim.lock:
                sim.status()
                captured = capture_dashboard(sim, "V01")
            dashboard_view(captured)


def projection(sim, source="V01", target=None, token=None):
    with sim.lock:
        captured = capture_dashboard(sim, source, target)
    return dashboard_view(captured, token)


class M4DashboardTests(TestCase):
    def test_every_scenario_exercises_the_actual_scheduler_and_expected_outcome(self):
        self.assertEqual(SCENARIOS.keys(), EXPECTED.keys())
        for name, disposition in EXPECTED.items():
            with self.subTest(name=name):
                sim, demo = fixture(name)
                advance(sim, demo, 355 if name == "low_doubt" else 130 if name == "capacity" else 30)
                snap = sim.live_verification_snapshot()
                self.assertTrue(any(outcome.disposition == disposition for outcome in snap.recent_outcomes))
                first = snap.recent_outcomes[0]
                self.assertEqual(first.session.route.value, "low_doubt_audit" if name == "low_doubt" else "critical_claim")
                self.assertGreater(dict(sim.verification_snapshot().totals)["dispatched"], 0)
                counts = dict(snap.counters)
                if name == "active":
                    self.assertEqual(counts["query_offers"], 1)
                    self.assertEqual(counts["replies_delivered"], 1)
                if name == "capacity":
                    self.assertGreater(counts["session_capacity_deferrals"], 0)
                    self.assertGreater(counts["budget_deferrals"], 0)
                if name in {"visibility", "clearance"}:
                    self.assertIsNone(first.assessment.result.direction)
                if name == "shared_lineage":
                    self.assertEqual(first.assessment.counts.groups, 1)
                if name == "conflict":
                    self.assertEqual(first.assessment.diagnostics.conflict, 1)

    def test_projection_pending_live_and_historical_outcomes_and_token_reuse(self):
        sim, demo = fixture("active")
        advance(sim, demo, 1)
        pending = projection(sim)
        self.assertEqual(pending["body"]["claims"][0]["state"], "QUEUED")
        advance(sim, demo, 1)
        live = projection(sim)
        self.assertEqual(live["usage"]["sessions"], 1)
        self.assertEqual(live["body"]["sessions"][0]["state"], "AWAITING_RESPONSES")
        self.assertEqual(live["body"]["assessment"]["counts"]["eligible"], 1)
        advance(sim, demo, 1)
        done = projection(sim)
        self.assertEqual(done["usage"]["sessions"], 0)
        self.assertEqual(done["body"]["outcomes"][0]["disposition"], "CORROBORATED")
        self.assertEqual(done["body"]["assessment"]["counts"]["eligible"], 2)
        self.assertNotIn("body", projection(sim, token=done["token"]))
        self.assertIn("body", projection(sim, "V02", token=done["token"]))
        self.assertIn("body", projection(sim, target="1:unknown", token=done["token"]))
        advance(sim, demo, 84)
        archived = projection(sim)
        self.assertEqual(archived["body"]["claims"][0]["lifecycle"], "expired")
        self.assertEqual(archived["body"]["claims"][0]["state"], "CORROBORATED")
        sim.reset()
        reset = projection(sim, token=archived["token"])
        self.assertGreater(reset["generation"], archived["generation"])
        self.assertEqual(reset["body"]["outcomes"], [])
        self.assertIsNone(reset["body"]["assessment"])

    def test_claim_relay_and_supersession_are_bounded_observations(self):
        sim = make_live()
        data = message(sim)
        origin = sim.send_application_message("V01", sim.vehicles["V01"].rsu, wire(data))
        relay = sim.send_application_message("V02", sim.vehicles["V02"].rsu, wire(data), relayed=True)
        self.assertEqual((origin.status, relay.status), ("accepted", "duplicate"))
        first = projection(sim)["body"]["claims"][0]
        self.assertEqual(first["relays"][0]["sender_id"], "V02")
        self.assertEqual(first["state"], "UNEXAMINED")
        correction = message(sim, claim_id="correction")
        correction["payload"]["supersedes"] = "c1"
        sim.send_application_message("V01", sim.vehicles["V01"].rsu, wire(correction))
        projected = projection(sim, target="1:c1")["body"]["claims"]
        self.assertEqual([(c["id"], c["lifecycle"]) for c in projected], [("correction", "current"), ("c1", "superseded")])
        self.assertEqual(projected[0]["supersedes"], "c1")
        for offset in range(12):
            sim.step(.1)
            sim.send_application_message("V01", sim.vehicles["V01"].rsu, wire(message(sim, claim_id=f"extra-{offset}")))
        view = projection(sim, target="1:c1")
        self.assertEqual(len(view["body"]["claims"]), CLAIM_LIMIT)
        self.assertTrue(any(c["target"] == "1:c1" for c in view["body"]["claims"]))

        live, demo = fixture("active")
        advance(live, demo, 2)
        self.assertEqual(live.live_verification_snapshot().live_session_count, 1)
        correction = message(live, claim_id="correction")
        correction["payload"]["supersedes"] = "fixture-1"
        live.send_application_message("V01", live.vehicles["V01"].rsu, wire(correction))
        self.assertEqual(projection(live, target="1:fixture-1")["body"]["sessions"], [])
        self.assertEqual(live.live_verification_snapshot().live_session_count, 1)
        advance(live, demo, 1)
        historical = projection(live, target="1:fixture-1")["body"]
        self.assertEqual(historical["outcomes"][0]["disposition"], "CANCELLED")

    def test_evidence_projection_is_bounded_and_has_no_truth_fields(self):
        sim, demo = fixture("active", truth_id="label-hidden-from-verifier")
        advance(sim, demo, 4)
        capture = capture_dashboard(sim, "V01")
        evidence = replace(capture.assessment, evidence=capture.assessment.evidence*64,
                           groups=capture.assessment.groups*16)
        snapshot = replace(capture.snapshot, recent_outcomes=capture.snapshot.recent_outcomes*32)
        view = dashboard_view(replace(capture, assessment=evidence, snapshot=snapshot))
        self.assertEqual(len(view["body"]["assessment"]["evidence"]), EVIDENCE_LIMIT)
        self.assertEqual(len(view["body"]["assessment"]["groups"]), GROUP_LIMIT)
        self.assertEqual(len(view["body"]["outcomes"]), RECENT_LIMIT)
        encoded = json.dumps(view)
        for hidden in ("label-hidden-from-verifier", '"scenario"', '"attacker"', '"event_id"', '"ground_truth"'):
            self.assertNotIn(hidden, encoded)
        self.assertLess(len(encoded), 48 * 1024)
        other, second = fixture("active", truth_id="different-hidden-id")
        advance(other, second, 4)
        self.assertEqual(projection(sim), projection(other))

    def test_polling_does_not_execute_any_runtime_action_or_consume_rng(self):
        sim, demo = fixture("active")
        advance(sim, demo, 2)
        before = sim.live_verification_snapshot()
        rng = sim.evidence_collection.radio_rng.getstate()
        with patch.object(sim.live_verification, "prepare", side_effect=AssertionError("prepare")), \
                patch.object(sim.verification_scheduler, "dispatch", side_effect=AssertionError("dispatch")), \
                patch.object(sim, "send_witness_query", side_effect=AssertionError("query")), \
                patch("backend.core.engine.assess_claim", side_effect=AssertionError("assessment")):
            token = projection(sim)["token"]
            for _ in range(12):
                self.assertNotIn("body", projection(sim, token=token))
        self.assertEqual(sim.live_verification_snapshot(), before)
        self.assertEqual(sim.evidence_collection.radio_rng.getstate(), rng)

    def test_enabled_polled_and_unpolled_runs_preserve_security_and_outcomes(self):
        def trial(poll, mode):
            sim = make_live(traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(),
                            evidence_settings=EvidenceSettings())
            sim.set_config({"trust_mode": mode})
            demo = begin_scenario(sim, "active")
            advance(sim, demo, 30, poll=poll)
            sim.set_scenario("combined")
            advance(sim, demo, 100, poll=poll)
            collector = sim.evidence_collection
            state = (sim.status(), sim.simulation_report(), tuple(sim.outcomes), sim.verification_snapshot(),
                     tuple(sim.latest_traffic_evidence(k) for k in sim.vehicles),
                     tuple(sim.latest_doubt(k) for k in sim.vehicles),
                     tuple(sim.application_claims_for_source(k, sim.application_episode(k)) for k in sim.vehicles),
                     tuple(collector.store.by_source(k, sim.t) for k in sim.vehicles), collector._queries,
                     sim.live_verification_snapshot(), sim.rng.getstate(), sim.visual_rng.getstate(),
                     sim.verification_scheduler._rng.getstate(), sim.application_ingress.radio_rng.getstate(),
                     collector.radio_rng.getstate())
            return state
        for mode in ("legacy", "adaptive"):
            with self.subTest(mode=mode):
                self.assertEqual(trial(True, mode), trial(False, mode))
