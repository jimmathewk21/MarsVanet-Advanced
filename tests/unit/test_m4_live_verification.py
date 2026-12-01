from dataclasses import FrozenInstanceError, asdict, replace
import unittest
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.core.m4_runtime import LiveRuntime
from backend.security.doubt.models import DoubtSettings
from backend.security.m2_traffic.windows import WindowLengths
from backend.security.m4.assessment import Disposition, LineageKind, LineageLink, Method
from backend.security.m4.collection import CollectionSettings
from backend.security.m4.corroboration import assess_claim
from backend.security.m4.ingress import ApplicationSettings, IssuerPolicy
from backend.security.m4.messages import APPLICATION_TRAFFIC
from backend.security.m4.outcomes import OUTCOME_SCHEMA
from backend.security.m4.sessions import LiveVerificationSettings, SessionState
from backend.security.m4.transport import encode_wire
from backend.security.verification.models import (ClaimImportance, ClaimObservation, ClaimScope, EligibilityRoute,
                                                   VerificationSettings)
from research.synthetic_m4.environment import ObstructionEvent, SyntheticEnvironment
from tests.unit.test_m4_evidence_collection import AREA, OBSTRUCTION, issue_claim, make_sensor
from tests.unit.test_m4_messages import message, wire
from tests.unit.test_verification_scheduler import result as doubt_fixture


def make_live(*, settings=LiveVerificationSettings(), verification=None, collector=CollectionSettings(), **kwargs):
    authorities = tuple(f"authority-{n}" for n in range(1, 4))
    sources = tuple(f"V{n:02}" for n in range(1, 13))
    policies = tuple(IssuerPolicy(name, "fixture-v1", sources, f"RSU-{index}", AREA.road_id)
                     for index, name in enumerate(authorities, 1))
    sim = SimEngine(application_settings=ApplicationSettings(issuer_policies=policies), collection_settings=collector,
                    doubt_settings=DoubtSettings(m2_reference_scopes=("local", "regional", "global")),
                    verification_settings=verification or VerificationSettings(claim_authorities=authorities),
                    live_verification_settings=settings, **kwargs)
    sim.set_config({"loss_probability": 0})
    return sim


def deliver_claim(sim, *, source="V01", claim_id="c1", area=AREA, expires=None, supersedes=None, emergency=True):
    data = message(sim, source, claim_id, semantic="emergency_claim" if emergency else "factual_claim", expires=expires)
    data["payload"]["scope"] = asdict(area)
    if supersedes is not None:
        data["payload"]["supersedes"] = supersedes
    result = sim.send_application_message(source, sim.vehicles[source].rsu, wire(data))
    assert result.status == "accepted", result.status
    return result.claim


def grant(sim, claim, *, expires=None):
    rsu = sim.vehicles[claim.key.source_id].rsu
    return sim.grant_application_criticality(claim.key, issuer=f"authority-{rsu[-1]}",
                                              expires_at=claim.content.expires_at if expires is None else expires)


def capture_from(sim, sensor, source, *, publish=True, area=AREA, **kwargs):
    capture = sensor.sample(sim.sensor_pose(source), area, **kwargs)
    assert sim.retain_sensor_capture(capture) == "accepted"
    if publish:
        result = sim.send_observation(source, sim.vehicles[source].rsu, encode_wire(capture))
        assert result.status == "accepted", result.status
    return capture


def obstruction_sensor():
    return make_sensor((ObstructionEvent("truth-only", OBSTRUCTION, 0, 8),))


def advance(sim, steps):
    for _ in range(steps):
        sim.step(.1)


class LiveVerificationTests(unittest.TestCase):
    def outcome(self, sim):
        item, = sim.live_verification_snapshot().recent_outcomes
        self.assertEqual(item.schema, OUTCOME_SCHEMA)
        return item

    def test_requires_explicit_opt_in_and_prerequisites(self):
        plain = SimEngine()
        self.assertIsNone(plain.live_verification_snapshot())
        with self.assertRaises(ValueError):
            SimEngine(live_verification_settings=LiveVerificationSettings())
        sim = make_live()
        self.assertIsNone(sim.traffic_features)
        claim = deliver_claim(sim)
        self.assertIsNone(claim.criticality)
        self.assertIsNone(sim.grant_application_criticality(claim.key, issuer="V01", expires_at=1))
        advance(sim, 2)
        self.assertEqual(sim.live_verification_snapshot().recent_handoffs, ())
        sim.next_verification_settings = (None, None)
        sim.reset()
        self.assertIsNone(sim.live_verification_snapshot())

    def test_authorized_critical_resolves_exact_claim_and_passive_sufficiency(self):
        sim = make_live()
        sensor = obstruction_sensor()
        roots = [capture_from(sim, sensor, source).key for source in ("V02", "V03")]
        claim = deliver_claim(sim, claim_id="z-critical")
        issue_claim(sim, claim_id="a-ordinary")
        self.assertEqual(sim.verification_snapshot().pending, ())
        self.assertIsNotNone(grant(sim, claim))
        self.assertEqual(sim.verification_snapshot().pending[0].claim_id, "z-critical")
        sim.step(.1)
        item = self.outcome(sim)
        self.assertEqual(item.session.claim_key, claim.key)
        self.assertEqual(item.session.route, EligibilityRoute.CRITICAL_CLAIM)
        self.assertEqual(item.disposition, "CORROBORATED")
        self.assertEqual(item.session.passive_roots, tuple(roots))
        self.assertEqual(item.session.queries, ())
        self.assertEqual(dict(sim.live_verification_snapshot().counters)["passive_only_completions"], 1)
        with self.assertRaises(FrozenInstanceError):
            item.disposition = "CANCELLED"

    def test_critical_stage3_input_without_stage4b_grant_is_rejected_on_handoff(self):
        sim = make_live()
        claim = deliver_claim(sim)
        key = claim.key
        unchecked = ClaimObservation(key.run_id, key.source_id, key.episode, key.claim_id,
                                     ClaimImportance.CRITICAL, 0, 4)
        self.assertEqual(sim.submit_verification_claim(unchecked, authority="authority-1").outcome, "admitted")
        sim.step(.1)
        snap = sim.live_verification_snapshot()
        self.assertEqual(snap.sessions, ())
        self.assertEqual(snap.recent_handoffs[-1].disposition, "CRITICAL_AUTHORIZATION_UNAVAILABLE")

        sim = make_live()
        claim = deliver_claim(sim)
        key = claim.key
        rsu = sim.vehicles[key.source_id].rsu
        unchecked = ClaimObservation(key.run_id, key.source_id, key.episode, key.claim_id,
                                     ClaimImportance.CRITICAL, 0, 4, ClaimScope(rsu=rsu))
        self.assertEqual(sim.submit_verification_claim(unchecked, authority=f"authority-{rsu[-1]}").outcome, "admitted")
        self.assertIsNotNone(grant(sim, claim, expires=1.))
        sim.step(.1)
        self.assertEqual(sim.live_verification_snapshot().recent_handoffs[-1].disposition,
                         "CRITICAL_AUTHORIZATION_UNAVAILABLE")

    def test_active_reply_enters_after_delivery_reassesses_and_blocks_duplicate_mutation(self):
        sim = make_live()
        sensor = obstruction_sensor()
        passive = capture_from(sim, sensor, "V02")
        additional = capture_from(sim, sensor, "V03", publish=False)
        claim = deliver_claim(sim)
        grant(sim, claim)
        sim.step(.1)
        session, = sim.live_verification_snapshot().sessions
        self.assertEqual(session.state, SessionState.AWAITING_RESPONSES)
        query, = session.queries
        self.assertEqual(query.witness_id, "V03")
        reply = sim.build_witness_reply("V03", query.query_id)
        sim.step(.1)
        item = self.outcome(sim)
        self.assertEqual(item.disposition, "CORROBORATED")
        self.assertEqual(item.session.passive_roots, (passive.key,))
        self.assertEqual(item.session.active_roots, (additional.key,))
        view = sim.live_verification_snapshot()
        counts = dict(view.counters)
        self.assertEqual((counts["query_offers"], counts["queries_delivered"], counts["replies_delivered"]), (1, 1, 1))
        self.assertEqual(view.accepted_reply_bytes_in_window, item.session.queries[0].reply_bytes)
        self.assertEqual(sim.send_witness_reply("V03", sim.vehicles["V03"].rsu, encode_wire(reply)).status,
                         "duplicate_reply")
        advance(sim, 3)
        self.assertEqual(self.outcome(sim), item)

    def test_true_clear_contradicts_and_apparently_independent_false_reports_can_pass(self):
        for false_reports, expected in ((False, "CONTRADICTED"), (True, "CORROBORATED")):
            with self.subTest(false_reports=false_reports):
                sim = make_live()
                sensor = make_sensor(false_detection_probability=int(false_reports))
                for source in ("V02", "V03"):
                    capture_from(sim, sensor, source)
                claim = deliver_claim(sim)
                grant(sim, claim)
                before = tuple((v.reputation, v.m2_stage) for v in sim.vehicles.values())
                sim.step(.1)
                self.assertEqual(self.outcome(sim).disposition, expected)
                self.assertEqual(before, tuple((v.reputation, v.m2_stage) for v in sim.vehicles.values()))

    def test_deterministic_low_audit_uses_the_real_scheduler_and_can_find_false_claim(self):
        sim = make_live(verification=VerificationSettings(audit_probability=1.0, audit_seed=31))
        sensor = make_sensor()
        for source in ("V02", "V03"):
            capture_from(sim, sensor, source)
        claim = issue_claim(sim)
        result = doubt_fixture(0, "V01", episode=sim.application_episode("V01"), rsu=sim.vehicles["V01"].rsu,
                               m2=0, physical=((0, 0),))
        sim.verification_scheduler.observe(0, (result,))
        self.assertEqual(sim.verification_scheduler.snapshot(0, (result,)).pending[0].route,
                         EligibilityRoute.LOW_DOUBT_AUDIT)
        with patch.object(sim, "_verification_results", side_effect=lambda: (replace(result, evaluated_at=sim.t),)):
            sim.step(.1)
        item = self.outcome(sim)
        self.assertEqual(item.session.claim_key, claim.key)
        self.assertEqual((item.session.route, item.disposition), (EligibilityRoute.LOW_DOUBT_AUDIT, "CONTRADICTED"))

    def test_elevated_advisory_selects_newest_with_id_tie_break_or_reports_no_claim(self):
        for available in (True, False):
            with self.subTest(available=available):
                sim = make_live()
                if available:
                    issue_claim(sim, claim_id="older")
                advance(sim, 2)
                if available:
                    sensor = obstruction_sensor()
                    capture_from(sim, sensor, "V02")
                    capture_from(sim, sensor, "V03")
                    issue_claim(sim, claim_id="z-tie")
                    chosen = issue_claim(sim, claim_id="a-tie")
                    issue_claim(sim, claim_id="0-accusation", semantic="accusation")
                current = doubt_fixture(sim.t, "V01", episode=sim.application_episode("V01"),
                                        rsu=sim.vehicles["V01"].rsu, physical=((.1, .8), (.2, .8)))
                sim.verification_scheduler.observe(sim.t, (current,))
                with patch.object(sim, "_verification_results", side_effect=lambda: (replace(current, evaluated_at=sim.t),)):
                    sim.step(.1)
                snapshot = sim.live_verification_snapshot()
                if available:
                    item = self.outcome(sim)
                    self.assertEqual((item.session.claim_key, item.session.route, item.disposition),
                                     (chosen.key, EligibilityRoute.ELEVATED_DOUBT, "CORROBORATED"))
                else:
                    self.assertEqual(snapshot.recent_handoffs[-1].disposition, "NO_ELIGIBLE_CLAIM")
                    self.assertEqual(snapshot.recent_outcomes, ())

    def test_conflict_and_known_shared_lineage(self):
        sim = make_live()
        capture_from(sim, obstruction_sensor(), "V02")
        capture_from(sim, make_sensor(), "V03")
        claim = deliver_claim(sim)
        grant(sim, claim)
        sim.step(.1)
        self.assertEqual(self.outcome(sim).disposition, "INCONCLUSIVE_CONFLICT")
        sim = make_live()
        sensor = obstruction_sensor()
        for source in ("V02", "V03"):
            capture = capture_from(sim, sensor, source)
            link = LineageLink(capture.key, LineageKind.CAPTURE_CHAIN, "trusted-shared")
            self.assertEqual(sim.annotate_live_verification_lineage(link), "accepted")
            self.assertEqual(sim.annotate_live_verification_lineage(link), "duplicate")
        claim = deliver_claim(sim)
        grant(sim, claim)
        sim.step(.1)
        item = self.outcome(sim)
        self.assertEqual((item.disposition, item.assessment.counts.groups), ("INCONCLUSIVE_INSUFFICIENT", 1))

    def test_loss_and_occlusion_cannot_become_negative_evidence(self):
        sim = make_live(settings=LiveVerificationSettings(query_timeout=.4))
        sensor = obstruction_sensor()
        capture_from(sim, sensor, "V02", publish=False)
        capture_from(sim, sensor, "V03", publish=False, occluded=True)
        claim = deliver_claim(sim)
        grant(sim, claim)
        sim.config["loss_probability"] = .1
        with patch.object(sim.evidence_collection.radio_rng, "random", side_effect=(.9, 0.0)):
            advance(sim, 6)
        item = self.outcome(sim)
        self.assertEqual(item.disposition, "INCONCLUSIVE_INSUFFICIENT")
        self.assertEqual(item.assessment.diagnostics.negative_mass, 0)
        self.assertEqual(item.session.queries[0].reply, "expired")
        self.assertEqual(item.session.queries[0].reply_delivery, "not_delivered")
        self.assertEqual(dict(sim.live_verification_snapshot().counters)["query_timeouts"], 1)

    def test_session_query_cap_and_shared_byte_window(self):
        sim = make_live(settings=LiveVerificationSettings(queries_per_session=1))
        sensor = obstruction_sensor()
        for source in ("V02", "V03"):
            capture_from(sim, sensor, source, publish=False)
        claim = deliver_claim(sim)
        grant(sim, claim)
        advance(sim, 2)
        item = self.outcome(sim)
        self.assertIn("SESSION_QUERY_LIMIT", item.reasons)
        self.assertEqual(len(item.session.queries), 1)
        for settings in (LiveVerificationSettings(offer_bytes_per_window=500, query_timeout=.3),
                         LiveVerificationSettings(accepted_reply_bytes_per_window=1, query_timeout=.3)):
            sim = make_live(settings=settings)
            capture_from(sim, obstruction_sensor(), "V02", publish=False)
            claim = deliver_claim(sim)
            grant(sim, claim)
            advance(sim, 5)
            item = self.outcome(sim)
            self.assertIn("REPLY_WINDOW_BUDGET", item.reasons)
            view = sim.live_verification_snapshot()
            self.assertEqual(view.accepted_reply_bytes_in_window, 0)
            self.assertEqual(view.offered_bytes_in_window, item.session.queries[0].query_bytes)

    def test_session_slots_leave_the_next_stage3_handoff_pending(self):
        sim = make_live(settings=LiveVerificationSettings(sessions=1, offer_bytes_per_window=1))
        small = replace(AREA, bounds=(12., 21., 19., 27.))
        capture_from(sim, obstruction_sensor(), "V03", publish=False)
        a = deliver_claim(sim, source="V01")
        b = deliver_claim(sim, source="V02", area=small)
        self.assertIsNotNone(grant(sim, a))
        self.assertIsNotNone(grant(sim, b))
        sim.step(.1)
        waiting, = sim.verification_snapshot().pending
        self.assertEqual(waiting.vehicle_id, "V02")
        self.assertEqual(len(sim.live_verification_snapshot().sessions), 1)
        sim.step(.1)
        view = sim.live_verification_snapshot()
        self.assertEqual(dict(view.counters)["session_capacity_deferrals"], 1)
        live = sim.live_verification
        live.accept_handoff(waiting, LiveRuntime(sim))
        live.accept_handoff(waiting, LiveRuntime(sim))
        self.assertEqual([h.disposition for h in sim.live_verification_snapshot().recent_handoffs],
                         ["STARTED", "SESSION_CAPACITY", "DUPLICATE_HANDOFF"])

    def test_rolling_query_budget_defers_a_second_scope_and_releases_after_five_seconds(self):
        sim = make_live(settings=LiveVerificationSettings(queries_per_window=1))
        near = replace(AREA, bounds=(12., 21., 19., 27.))
        capture_from(sim, obstruction_sensor(), "V03", publish=False)
        a = deliver_claim(sim, source="V01")
        b = deliver_claim(sim, source="V02", area=near)
        grant(sim, a)
        grant(sim, b)
        sim.step(.1)
        view = sim.live_verification_snapshot()
        self.assertEqual(view.query_offers_in_window, 1)
        self.assertIn("QUERY_WINDOW_BUDGET", view.sessions[1].reasons)
        advance(sim, 52)
        self.assertEqual(sim.live_verification_snapshot().query_offers_in_window, 0)

    def test_claim_and_candidate_deadlines_have_distinct_terminal_dispositions(self):
        for claim_limited in (True, False):
            with self.subTest(claim_limited=claim_limited):
                verify = VerificationSettings(claim_authorities=("authority-1", "authority-2", "authority-3"),
                                              candidate_lifetime=10 if claim_limited else .35)
                sim = make_live(settings=LiveVerificationSettings(accepted_reply_bytes_per_window=1), verification=verify)
                capture_from(sim, obstruction_sensor(), "V02", publish=False)
                claim = deliver_claim(sim, expires=.35 if claim_limited else 8)
                grant(sim, claim)
                advance(sim, 4)
                item = self.outcome(sim)
                expected = ("EXPIRED", "CLAIM_EXPIRED") if claim_limited else (
                    "INCONCLUSIVE_INSUFFICIENT", "CANDIDATE_DEADLINE")
                self.assertEqual(item.disposition, expected[0])
                self.assertIn(expected[1], item.reasons)
                self.assertEqual(len(item.session.queries), 1)
                self.assertAlmostEqual(item.session.deadline, .35)

    def test_supersession_cancels_and_old_query_no_longer_accepts_replies(self):
        sim = make_live()
        capture_from(sim, obstruction_sensor(), "V02", publish=False)
        original = deliver_claim(sim)
        grant(sim, original)
        sim.step(.1)
        query = sim.live_verification_snapshot().sessions[0].queries[0]
        reply = sim.build_witness_reply("V02", query.query_id)
        newer = deliver_claim(sim, claim_id="new", supersedes="c1")
        self.assertIsNotNone(sim.application_claim(newer.key))
        self.assertEqual(sim.send_witness_reply("V02", sim.vehicles["V02"].rsu, encode_wire(reply)).status,
                         "query_unavailable")
        sim.step(.1)
        item = self.outcome(sim)
        self.assertEqual(item.disposition, "CANCELLED")
        self.assertIn("CLAIM_SUPERSEDED_OR_REMOVED", item.reasons)
        self.assertEqual(sim.send_witness_reply("V02", sim.vehicles["V02"].rsu, encode_wire(reply)).status,
                         "query_unavailable")

    def test_departure_reappearance_pausing_and_reset(self):
        sim = make_live()
        capture_from(sim, obstruction_sensor(), "V02", publish=False)
        claim = deliver_claim(sim)
        grant(sim, claim)
        sim.step(.1)
        before = sim.live_verification_snapshot()
        sim.set_running(False)
        sim.step(.2)
        self.assertEqual(sim.live_verification_snapshot(), before)
        sim.set_running(True)
        sim.vehicles["V01"].mobility_active = False
        with patch.object(sim, "_move"):
            sim.step(.1)
        self.assertIn("CLAIMANT_EPISODE_ENDED", self.outcome(sim).reasons)
        sim.step(.1)
        self.assertNotEqual(sim.application_episode("V01"), claim.key.episode)
        self.assertIsNone(sim.application_claim(claim.key))
        sim.reset()
        snap = sim.live_verification_snapshot()
        self.assertNotEqual(snap.run_id, before.run_id)
        self.assertEqual((snap.sessions, snap.recent_outcomes, snap.recent_handoffs), ((), (), ()))

    def test_stale_assessment_rejected_on_unlocked_revision_change(self):
        sim = make_live()
        sensor = obstruction_sensor()
        capture_from(sim, sensor, "V02")
        capture = capture_from(sim, sensor, "V03", publish=False)
        claim = deliver_claim(sim)
        grant(sim, claim)

        def concurrent_observation(*args, **kwargs):
            self.assertFalse(sim.lock._is_owned())
            result = sim.send_observation("V03", sim.vehicles["V03"].rsu, encode_wire(capture))
            self.assertEqual(result.status, "accepted")
            return assess_claim(*args, **kwargs)

        with patch("backend.core.engine.assess_claim", side_effect=concurrent_observation):
            sim.step(.1)
        self.assertEqual(sim.live_verification_snapshot().recent_outcomes, ())
        self.assertEqual(dict(sim.live_verification_snapshot().counters)["stale_assessments"], 1)
        sim.step(.1)
        self.assertEqual(self.outcome(sim).disposition, "CORROBORATED")

    def test_old_generation_assessment_cannot_publish_after_reset(self):
        sim = make_live()
        sensor = obstruction_sensor()
        for source in ("V02", "V03"):
            capture_from(sim, sensor, source)
        claim = deliver_claim(sim)
        grant(sim, claim)

        def reset_during_math(*args, **kwargs):
            self.assertFalse(sim.lock._is_owned())
            sim.reset()
            return assess_claim(*args, **kwargs)

        with patch("backend.core.engine.assess_claim", side_effect=reset_during_math):
            sim.step(.1)
        snap = sim.live_verification_snapshot()
        self.assertNotEqual(snap.run_id, claim.key.run_id)
        self.assertEqual((snap.live_session_count, snap.outstanding_queries, snap.recent_outcomes), (0, 0, ()))

    def test_method_selection_and_unavailable_legacy_confidence(self):
        for method in (Method.UNWEIGHTED, Method.REPUTATION):
            sim = make_live(settings=LiveVerificationSettings(method=method))
            sensor = obstruction_sensor()
            capture_from(sim, sensor, "V02")
            capture_from(sim, sensor, "V03")
            claim = deliver_claim(sim)
            grant(sim, claim)
            sim.step(.1)
            item = self.outcome(sim)
            self.assertIs(item.session.method, method)
            if method is Method.REPUTATION:
                self.assertIs(item.assessment.disposition, Disposition.NON_ASSESSABLE)
                self.assertIn("ADAPTIVE_CONFIDENCE_UNAVAILABLE", item.reasons)
                self.assertEqual(item.session.queries, ())
            else:
                self.assertEqual(item.disposition, "CORROBORATED")

    def test_live_transport_follows_safety_and_offers_enter_stage2(self):
        sim = make_live(traffic_windows=WindowLengths())
        advance(sim, 4)
        sensor = obstruction_sensor()
        capture_from(sim, sensor, "V02")
        capture_from(sim, sensor, "V03", publish=False)
        claim = deliver_claim(sim)
        grant(sim, claim)
        with patch.object(sim, "_record_packet", wraps=sim._record_packet) as record, \
                patch.object(sim.traffic_features, "observe_packet", wraps=sim.traffic_features.observe_packet) as features:
            sim.step(.1)
            kinds = [call.args[2] for call in record.call_args_list]
            self.assertIn("SAFETY", kinds)
            self.assertEqual(kinds[-1], APPLICATION_TRAFFIC)
            self.assertEqual(sum(call.args[2]["traffic"] == APPLICATION_TRAFFIC for call in features.call_args_list), 1)
            sim.step(.1)
            self.assertEqual(sum(call.args[2]["traffic"] == APPLICATION_TRAFFIC for call in features.call_args_list), 2)
        self.assertEqual(self.outcome(sim).disposition, "CORROBORATED")

    def test_hidden_truth_labels_do_not_change_live_outcomes(self):
        outcomes = []
        for label in ("offline-A", "offline-B"):
            sim = make_live()
            sensor = make_sensor((ObstructionEvent(label, OBSTRUCTION, 0, 4),))
            capture_from(sim, sensor, "V02")
            capture_from(sim, sensor, "V03", publish=False)
            claim = deliver_claim(sim)
            grant(sim, claim)
            with patch.object(SyntheticEnvironment, "visible_extents", side_effect=AssertionError("Truth read")):
                advance(sim, 2)
            outcomes.append(self.outcome(sim))
        self.assertEqual(*outcomes)
