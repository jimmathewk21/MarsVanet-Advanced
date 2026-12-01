from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.security.doubt.models import DOUBT_SCHEMA, DoubtResult, DoubtSettings, FamilyScore, PhysicalObservation
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import (
    EVIDENCE_SCHEMA, BaselineEvidence, EvidenceQuality, EvidenceSettings, TrafficEvidence,
)
from backend.security.m2_traffic.preprocessing import SCHEMA, Context
from backend.security.m2_traffic.windows import WindowLengths
from backend.security.verification.models import (
    CandidateKind, ClaimImportance, ClaimObservation, ClaimScope, EligibilityRoute, VerificationSettings,
)
from backend.security.verification.scheduler import VerificationScheduler


AUTHORITY = "fixture"


def result(now, vehicle="V01", *, episode=1, rsu="RSU-1", region="west",
           m2=None, end=None, physical=(), run=0):
    traffic = None
    if m2 is not None:
        end = now if end is None else end
        traffic = TrafficEvidence(
            f"{vehicle}-{end}", EVIDENCE_SCHEMA, SCHEMA, vehicle, "medium", end, max(0, end-5), end, 5,
            Context(region, rsu, "dense", "fast"), "NORMAL",
            EvidenceQuality("complete", 5, 1, True, False, True, True, True, (), ()),
            BaselineEvidence("fixture", "matched", "local", None, 8, 4, 1, 0, end),
            (), (), (),
        )
    checks = tuple(PhysicalObservation("ABSOLUTE_PHYSICAL_VIOLATION" if severity else "COMPARABLE_PASS",
                                       time, time, severity=severity) for time, severity in physical)
    m3 = max((check.severity for check in checks), default=None)
    scores = tuple(score for score in (m2, m3) if score is not None)
    missing = 2-len(scores)
    return DoubtResult(
        DOUBT_SCHEMA, run, vehicle, episode, 0, now, rsu, region, "legacy",
        FamilyScore(m2, ()), FamilyScore(m3, ()), max(scores, default=None),
        sum(scores)/len(scores) if scores else None, (sum(scores)/2, (sum(scores)+missing)/2), missing/2,
        traffic, None, checks, None,
    )


def claim(item, identity="claim", *, expiry=20, scope=ClaimScope()):
    return ClaimObservation(item.run_id, item.vehicle_id, item.presence_episode, identity,
                            ClaimImportance.CRITICAL, item.evaluated_at, expiry, scope)


class VerificationSchedulerTests(unittest.TestCase):
    def scheduler(self, **overrides):
        return VerificationScheduler(VerificationSettings(claim_authorities=(AUTHORITY,), **overrides),
                                     seed=14, physical_max_age=5)

    def submit(self, scheduler, now, item, results, authority=AUTHORITY):
        return scheduler.submit_claim(now, item, authority=authority, results=results)

    def test_authorized_critical_claim_accepts_low_or_missing_doubt(self):
        scheduler = self.scheduler()
        for item in (result(4, m2=0, physical=((3, 0), (4, 0))), result(4, "V02", episode=2)):
            signed = claim(item)
            latest = (item,)
            self.assertEqual(self.submit(scheduler, 4, signed, latest, "self").reason,
                             "CLAIM_AUTHORITY_UNRECOGNIZED")
            self.assertEqual(self.submit(scheduler, 4, replace(signed, importance=ClaimImportance.ORDINARY),
                                         latest).reason, "CLAIM_NOT_CRITICAL")
            self.assertEqual(self.submit(scheduler, 4, signed, latest).outcome, "admitted")
            candidate, = scheduler.dispatch(4, latest)
            self.assertEqual(candidate.kind, CandidateKind.CLAIM_REQUEST)
            self.assertEqual(candidate.behavioral_doubt, item.behavioral_doubt)
            self.assertEqual(candidate.claim_id, signed.claim_id)
            self.assertEqual(candidate.priority_basis, AUTHORITY)
            with self.assertRaises(FrozenInstanceError):
                candidate.expires_at = 0
            self.assertEqual(self.submit(scheduler, 4, signed, latest).outcome, "duplicate")

    def test_physical_persistence_uses_distinct_checks_and_deduplicates_dispatch(self):
        scheduler = self.scheduler()
        for now in (1, 1.1, 1.2):
            current = (result(now, physical=((1, .8),)),)
            scheduler.observe(now, current)
            self.assertEqual(scheduler.snapshot(now, current).pending, ())
        current = (result(2, physical=((1, .8), (2, .7))),)
        scheduler.observe(2, current)
        advisory, = scheduler.dispatch(2, current)
        self.assertEqual(advisory.kind, CandidateKind.VEHICLE_ADVISORY)
        self.assertIsNone(advisory.claim_id)
        self.assertEqual(advisory.priority_basis, "m3")
        self.assertEqual(advisory.basis_score, .7)
        self.assertEqual(advisory.behavioral_doubt, .8)
        later = (replace(current[0], evaluated_at=2.1),)
        scheduler.observe(2.1, later)
        self.assertEqual(scheduler.snapshot(2.1, later).pending, ())

        scheduler = self.scheduler()
        simultaneous = replace(current[0], physical_observations=tuple(
            replace(item, received_at=2) for item in current[0].physical_observations
        ))
        scheduler.observe(2, (simultaneous,))
        advisory, = scheduler.dispatch(2, (simultaneous,))
        self.assertEqual(advisory.observed_at, 2)
        self.assertEqual(advisory.evidence_refs[0].reported_at, 2)

    def test_distinct_m2_windows_and_evidence_supersession(self):
        scheduler = self.scheduler()
        for now in (5, 8):  # At T+8, the new window overlaps the T+5 window.
            current = (result(now, m2=.8),)
            scheduler.observe(now, current)
            self.assertEqual(scheduler.snapshot(now, current).pending, ())
        current = (result(10, m2=.9),)
        scheduler.observe(10, current)
        pending, = scheduler.snapshot(10, current).pending
        self.assertEqual(pending.evidence_refs[0].observed_from, 5)
        self.assertEqual(pending.expires_at, 15)
        newer = (result(11, m2=.1),)
        self.assertEqual(scheduler.dispatch(11, newer), ())
        self.assertEqual(scheduler.snapshot(11, newer).recent_decisions[-1].reason, "EVIDENCE_SUPERSEDED")

    def test_persistence_cannot_combine_families_or_use_stale_results(self):
        scheduler = self.scheduler()
        scheduler.observe(5, (result(5, m2=.8),))
        scheduler.observe(6, (result(6, physical=((6, .8),)),))
        self.assertEqual(scheduler.snapshot(6, (result(6),)).pending, ())
        scheduler.observe(12, (result(6, physical=((5, .8), (6, .8))),))
        self.assertEqual(scheduler.snapshot(12, (result(12),)).pending, ())

    def test_audit_opportunities_require_full_known_low_support_and_one_draw(self):
        scheduler = self.scheduler(audit_probability=1)
        unknown = result(5)
        partial = result(5, "V02", m2=0)
        low = result(5, "V03", m2=.2, physical=((4, 0), (5, 0)))
        current = (unknown, partial, low)
        scheduler.observe(5, current)
        scheduler.observe(5, current)
        one, = scheduler.dispatch(5, current)
        self.assertEqual(one.vehicle_id, "V03")
        self.assertEqual(one.audit_interval_index, 0)
        scheduler.observe(5, current)
        totals = dict(scheduler.snapshot(5, current).totals)
        self.assertEqual((totals["audit_opportunities"], totals["audit_selected"]), (1, 1))
        self.assertEqual(scheduler.dispatch(5, current), ())
        new_window = (result(15, "V03", m2=0, physical=((14, 0), (15, 0))),)
        scheduler.observe(15, new_window)
        two, = scheduler.dispatch(15, new_window)
        self.assertEqual(two.audit_interval_index, 1)
        self.assertEqual(two.route, EligibilityRoute.LOW_DOUBT_AUDIT)

    def test_default_audit_rng_replays_with_stable_order_and_reset(self):
        def timeline(reverse=False, reset=False):
            scheduler = self.scheduler(audit_seed=31, dispatch_budget=12, audit_budget=12)
            all_runs = []
            for run in range(2 if reset else 1):
                scheduler.begin_run(run)
                selections = []
                for time in (5, 15, 30, 45, 60, 75):
                    values = tuple(result(time, f"V{i:02}", episode=i, run=run, m2=0,
                                          physical=((time-1, 0), (time, 0))) for i in range(1, 13))
                    scheduler.observe(time, tuple(reversed(values)) if reverse else values)
                    selections.extend((candidate.audit_interval_index, candidate.vehicle_id)
                                      for candidate in scheduler.dispatch(time, values))
                all_runs.append(selections)
            return all_runs
        expected, = timeline()
        self.assertTrue(expected)
        self.assertEqual(expected[0], (0, "V01"))
        self.assertEqual(timeline(reverse=True, reset=True), [expected, expected])
        engine = SimEngine(doubt_settings=DoubtSettings(), verification_settings=VerificationSettings())
        self.assertNotEqual(engine.verification_scheduler._rng.getstate(), engine.rng.getstate())

    def test_audit_loses_eligibility_when_doubt_becomes_unknown(self):
        scheduler = self.scheduler(audit_probability=1)
        low = (result(5, m2=0, physical=((4, 0), (5, 0))),)
        scheduler.observe(5, low)
        current = (result(6, physical=((4, 0), (5, 0))),)
        self.assertEqual(scheduler.dispatch(6, current), ())
        self.assertEqual(scheduler.snapshot(6, current).recent_decisions[-1].reason, "NO_LONGER_KNOWN_LOW")

    def test_fifo_with_global_per_vehicle_and_audit_budgets(self):
        scheduler = self.scheduler(dispatch_budget=3, audit_budget=1, audit_probability=1)
        now = 5
        current = tuple(result(now, f"V{i:02}", episode=i, m2=0, physical=((4, 0), (5, 0)))
                        for i in range(1, 5))
        scheduler.observe(now, current)
        for item, identity in ((current[0], "a"), (current[0], "b"), (current[1], "c")):
            self.assertEqual(self.submit(scheduler, now, claim(item, identity), current).outcome, "admitted")
        selected = scheduler.dispatch(now, current)
        self.assertEqual(tuple((candidate.vehicle_id, candidate.claim_id) for candidate in selected),
                         (("V01", "a"), ("V02", "c"), ("V03", None)))
        self.assertEqual(scheduler.dispatch(now, current), ())
        snapshot = scheduler.snapshot(now, current)
        self.assertEqual(snapshot.dispatches_in_interval, 3)
        self.assertEqual(snapshot.audits_in_interval, 1)
        self.assertEqual(dict(snapshot.totals)["budget_deferred"], 3)
        self.assertCountEqual((entry.reason for entry in snapshot.recent_decisions
                               if entry.outcome == "budget_deferred"),
                              ("VEHICLE_DISPATCH_BUDGET", "VEHICLE_DISPATCH_BUDGET",
                               "GLOBAL_DISPATCH_BUDGET"))
        fresh = tuple(replace(item, evaluated_at=10) for item in current)
        self.assertEqual(tuple(c.claim_id for c in scheduler.dispatch(10, fresh)), ("b",))

    def test_audit_budget_defers_audit_when_general_capacity_remains(self):
        scheduler = self.scheduler(audit_probability=1)
        current = (result(5, m2=0, physical=((4, 0), (5, 0))),
                   result(5, "V02", episode=2, m2=0, physical=((4, 0), (5, 0))))
        scheduler.observe(5, current)
        self.assertEqual(len(scheduler.dispatch(5, current)), 1)
        snapshot = scheduler.snapshot(5, current)
        self.assertEqual(snapshot.recent_decisions[-1].reason, "AUDIT_DISPATCH_BUDGET")
        self.assertEqual(len(snapshot.pending), 1)

    def test_capacity_preemption_and_bounded_claim_history(self):
        scheduler = self.scheduler(pending_capacity=2, pending_per_vehicle=1, claim_history_per_vehicle=1,
                                   audit_probability=1)
        current = (result(5, m2=0, physical=((4, 0), (5, 0))),
                   result(5, "V02", episode=2, m2=0, physical=((4, 0), (5, 0))),
                   result(5, "V03", episode=3), result(5, "V04", episode=4))
        scheduler.observe(5, current)
        for i in (2, 3):
            self.assertEqual(self.submit(scheduler, 5, claim(current[i]), current).outcome, "admitted")
        overflow = self.submit(scheduler, 5, claim(current[0]), current)
        self.assertEqual((overflow.outcome, overflow.reason), ("capacity_rejected", "GLOBAL_CAPACITY"))
        events = scheduler.snapshot(5, current)
        self.assertEqual(dict(events.totals)["preempted"], 2)
        scheduler.dispatch(5, current)
        self.assertEqual(self.submit(scheduler, 5, claim(current[2], "new"), current).reason,
                         "CLAIM_HISTORY_FULL")

    def test_per_vehicle_capacity_and_bounded_decision_retention(self):
        scheduler = self.scheduler(pending_per_vehicle=1)
        item = result(1)
        self.assertEqual(self.submit(scheduler, 1, claim(item), (item,)).outcome, "admitted")
        for n in range(40):
            self.assertEqual(self.submit(scheduler, 1, claim(item, f"other-{n}"), (item,)).reason,
                             "VEHICLE_CAPACITY")
        snapshot = scheduler.snapshot(1, (item,))
        self.assertEqual(len(snapshot.recent_decisions), 32)
        self.assertEqual(dict(snapshot.totals)["capacity_rejected"], 40)

    def test_claim_time_scope_lifetime_and_presence(self):
        scheduler = self.scheduler(candidate_lifetime=4)
        item = result(5)
        base = claim(item)
        self.assertEqual(self.submit(scheduler, 5, replace(base, run_id=1), (item,)).reason,
                         "CLAIM_PRESENCE_MISMATCH")
        self.assertEqual(self.submit(scheduler, 5, replace(base, observed_at=6), (item,)).reason,
                         "CLAIM_TIME_INVALID")
        self.assertEqual(self.submit(scheduler, 5, claim(item, "scoped", scope=ClaimScope(rsu="RSU-1")),
                                     (item,)).outcome, "admitted")
        self.assertEqual(self.submit(scheduler, 5, claim(item, "expires", expiry=6), (item,)).outcome,
                         "admitted")
        handover = (result(6, rsu="RSU-2"),)
        self.assertEqual(scheduler.dispatch(6, handover), ())
        decisions = scheduler.snapshot(6, handover).recent_decisions
        self.assertEqual({d.reason for d in decisions[-2:]}, {"CLAIM_SCOPE_CHANGED", "CANDIDATE_EXPIRED"})
        self.assertEqual(self.submit(scheduler, 6, claim(handover[0], "lifetime"), handover).outcome,
                         "admitted")
        self.assertEqual(scheduler.dispatch(10, (result(10),)), ())
        self.assertEqual(scheduler.snapshot(10, (result(10),)).recent_decisions[-1].reason,
                         "CANDIDATE_EXPIRED")

    def test_handover_keeps_current_physical_trigger_and_drops_traffic_trigger(self):
        scheduler = self.scheduler(elevated_observations=1)
        initial = (result(10, physical=((10, .8),)),
                   result(10, "V02", episode=2, m2=.8))
        scheduler.observe(10, initial)
        self.assertEqual(len(scheduler.snapshot(10, initial).pending), 2)
        handover = (result(11, rsu="RSU-2", physical=((10, .8),)),
                    result(11, "V02", episode=2, rsu="RSU-2"))
        candidate, = scheduler.dispatch(11, handover)
        self.assertEqual((candidate.vehicle_id, candidate.priority_basis), ("V01", "m3"))
        self.assertIn("EVIDENCE_SUPERSEDED", (d.reason for d in scheduler.snapshot(11, handover).recent_decisions))

    def test_reappearance_cannot_restart_same_vehicle_dispatch_budget(self):
        scheduler = self.scheduler()
        initial = (result(5),)
        self.submit(scheduler, 5, claim(initial[0]), initial)
        self.assertEqual(len(scheduler.dispatch(5, initial)), 1)
        returned = (result(6, episode=2),)
        self.assertEqual(self.submit(scheduler, 6, claim(returned[0]), returned).outcome, "admitted")
        self.assertEqual(scheduler.dispatch(6, returned), ())
        self.assertEqual(scheduler.snapshot(6, returned).recent_decisions[-1].reason, "VEHICLE_DISPATCH_BUDGET")

    def test_settings_validate_thresholds_time_and_budgets(self):
        for options in ({"low_doubt_threshold": .9}, {"audit_probability": float("nan")},
                        {"dispatch_budget": 3, "audit_budget": 4}, {"pending_capacity": 1},
                        {"audit_interval": 0}, {"claim_authorities": ("a", "a")}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                VerificationSettings(**options)


class VerificationIntegrationTests(unittest.TestCase):
    def engine(self, **kwargs):
        return SimEngine(doubt_settings=DoubtSettings(),
                         verification_settings=VerificationSettings(claim_authorities=(AUTHORITY,)), **kwargs)

    def test_disabled_by_default_and_observer_dependency(self):
        engine = SimEngine()
        self.assertIsNone(engine.verification_snapshot())
        self.assertIsNone(engine.submit_verification_claim(claim(result(0)), authority=AUTHORITY))
        self.assertEqual(engine.dispatch_verification_candidates(), ())
        with self.assertRaises(ValueError):
            SimEngine(verification_settings=VerificationSettings())

    def test_pause_handover_departure_reappearance_and_reset(self):
        engine = self.engine()
        current = engine.latest_doubt("V07")
        scoped = claim(current, "scoped", scope=ClaimScope(rsu=current.rsu))
        for item in (scoped, claim(current, "vehicle")):
            self.assertEqual(engine.submit_verification_claim(item, authority=AUTHORITY).outcome, "admitted")
        engine.set_running(False)
        engine.step(.25)
        self.assertEqual(engine.verification_snapshot().time, 0)
        self.assertEqual(engine.dispatch_verification_candidates(), ())
        engine.set_running(True)
        rsu = next(item for item in engine.rsus if item["id"] != current.rsu)
        locations = {"V07": dict(x=rsu["x"], y=rsu["y"], angle=0, speed=10)}
        engine.mobility_mode = "sumo"
        engine.sumo_bridge = SimpleNamespace(step=lambda dt: locations, close=lambda: None)
        engine.step(.1)
        self.assertEqual(tuple(item.claim_id for item in engine.verification_snapshot().pending), ("vehicle",))
        position = locations.pop("V07")
        engine.step(.1)
        self.assertEqual(engine.dispatch_verification_candidates(), ())
        self.assertIn("PRESENCE_ENDED", (entry.reason for entry in engine.verification_snapshot().recent_decisions))
        locations["V07"] = position
        engine.step(.1)
        self.assertNotEqual(engine.latest_doubt("V07").presence_episode, current.presence_episode)
        self.assertEqual(engine.submit_verification_claim(scoped, authority=AUTHORITY).reason,
                         "CLAIM_PRESENCE_MISMATCH")
        engine.set_mobility_mode("builtin")
        self.assertGreater(engine.verification_snapshot().run_id, current.run_id)
        engine.reset()
        self.assertEqual(engine.verification_snapshot().pending, ())
        self.assertEqual(engine.verification_snapshot().totals, ())

    def test_reconnect_preserves_valid_claim_and_budget_without_resuming_time(self):
        engine = self.engine()
        current = engine.latest_doubt("V07")
        for name in ("first", "second"):
            engine.submit_verification_claim(claim(current, name), authority=AUTHORITY)
        self.assertEqual(tuple(c.claim_id for c in engine.dispatch_verification_candidates()), ("first",))
        position = {key: getattr(engine.vehicles["V07"], key) for key in ("x", "y", "angle", "speed")}

        def fail(_):
            raise ConnectionError("fixture disconnect")

        engine.mobility_mode = "sumo"
        engine.sumo_bridge = SimpleNamespace(step=fail, close=lambda: None)
        engine.step(.1)
        with patch("backend.mobility.sumo.SumoBridge", return_value=SimpleNamespace(
                start=lambda: None, step=lambda dt: {"V07": position}, close=lambda: None)):
            engine.set_mobility_mode("sumo")
        snapshot = engine.verification_snapshot()
        self.assertEqual(snapshot.time, current.evaluated_at)
        self.assertEqual(snapshot.dispatches_in_interval, 1)
        self.assertEqual(tuple(c.claim_id for c in snapshot.pending), ("second",))
        self.assertEqual(engine.dispatch_verification_candidates(), ())
        engine.set_running(True)
        self.assertEqual(engine.dispatch_verification_candidates(), ())

    def test_ground_truth_metadata_is_excluded(self):
        observation = result(5, m2=0, physical=((4, 0), (5, 0)))
        left, right = self.engine(), self.engine()
        right.set_scenario("combined", "V01", "V07")
        for engine in (left, right):
            engine.t = 5
            with patch.object(engine, "_verification_results", return_value=(observation,)):
                engine.verification_scheduler.observe(5, (observation,))
                engine.submit_verification_claim(claim(observation), authority=AUTHORITY)
                self.assertEqual(engine.dispatch_verification_candidates()[0].behavioral_doubt, 0)
        self.assertEqual(left.verification_snapshot(), right.verification_snapshot())

    def test_scheduler_and_audit_rng_preserve_security_replay_and_doubt(self):
        for mode in ("legacy", "adaptive"):
            with self.subTest(mode=mode):
                args = dict(mobility_model="legacy" if mode == "legacy" else "lane_v2",
                            traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(),
                            evidence_settings=EvidenceSettings(),
                            doubt_settings=DoubtSettings(m2_reference_scopes=("local", "regional", "global")))
                baseline = SimEngine(**args)
                enabled = SimEngine(**args, verification_settings=VerificationSettings(audit_probability=1))
                for engine in (baseline, enabled):
                    engine.set_config({"trust_mode": mode})
                for tick in range(600):
                    if tick == 300:
                        for engine in (baseline, enabled):
                            engine.set_scenario("combined")
                    for engine in (baseline, enabled):
                        engine.step(.1)
                    if tick % 10 == 9:
                        enabled.dispatch_verification_candidates()
                    if tick % 30 == 29:
                        self.assertEqual(baseline.status(), enabled.status())
                        for vehicle in baseline.vehicles:
                            self.assertEqual(baseline.latest_doubt(vehicle), enabled.latest_doubt(vehicle))
                            self.assertEqual(baseline.latest_traffic_evidence(vehicle),
                                             enabled.latest_traffic_evidence(vehicle))
                self.assertEqual(baseline.simulation_report(), enabled.simulation_report())
                self.assertEqual(baseline.outcomes, enabled.outcomes)
                self.assertEqual(baseline.rng.getstate(), enabled.rng.getstate())
                self.assertEqual(baseline.visual_rng.getstate(), enabled.visual_rng.getstate())
                self.assertGreater(dict(enabled.verification_snapshot().totals)["audit_opportunities"], 0)
