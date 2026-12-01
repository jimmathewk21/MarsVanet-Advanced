"""Stage 3 dashboard compatibility, freshness and observational guarantees."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.api.doubt_verification import capture_dashboard, dashboard_view
from backend.core.engine import SimEngine
from backend.security.doubt.models import DoubtSettings
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.windows import WindowLengths
from backend.security.verification.models import ClaimImportance, ClaimObservation, ClaimScope, VerificationSettings


def engine(**options):
    return SimEngine(
        traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(), evidence_settings=EvidenceSettings(),
        doubt_settings=DoubtSettings(m2_reference_scopes=("local", "regional", "global")),
        verification_settings=VerificationSettings(claim_authorities=("test",), **options),
    )


def view(sim, vehicle="V07", **tokens):
    with sim.lock:
        capture = capture_dashboard(sim, vehicle)
    return dashboard_view(capture, **tokens)


def claim(sim, vehicle, identity, *, scope=ClaimScope(), lifetime=8):
    result = sim.latest_doubt(vehicle)
    item = ClaimObservation(result.run_id, vehicle, result.presence_episode, identity,
                            ClaimImportance.CRITICAL, sim.t, sim.t+lifetime, scope)
    return sim.submit_verification_claim(item, authority="test")


class DoubtDashboardTests(unittest.TestCase):
    def test_current_doubt_distinguishes_null_zero_partial_and_stale(self):
        sim = engine()
        first = view(sim)["doubt"]
        self.assertIsNone(first["behavioral_doubt"])
        self.assertIsNone(first["diagnostic_mean"])
        self.assertEqual(first["sensitivity_interval"], (0, 1))
        self.assertEqual(first["evidence_gap"], 1)
        for _ in range(15):
            sim.step(.1)
        partial = view(sim)["doubt"]
        self.assertEqual(partial["behavioral_doubt"], 0)
        self.assertIsNone(partial["m2"]["score"])
        self.assertEqual(partial["m3"]["score"], 0)
        self.assertEqual(partial["sensitivity_interval"], (0, .5))
        for _ in range(35):
            sim.step(.1)
        self.assertIn("CONTEXT_TRANSITION", view(sim)["doubt"]["m2"]["reason_codes"])
        for _ in range(150):
            sim.step(.1)
        eligible = view(sim)["doubt"]
        self.assertEqual(eligible["traffic"]["baseline"]["scope"], "global")
        self.assertLessEqual(len(eligible["physical"]), 4)
        self.assertEqual(len(eligible["traffic"]["features"]), 2)
        sim.t += 6
        stale = view(sim)["doubt"]
        self.assertIn("STALE_EVIDENCE", stale["m2"]["reason_codes"])
        self.assertIn("STALE_PHYSICAL_OBSERVATIONS", stale["m3"]["reason_codes"])
        self.assertIsNone(stale["behavioral_doubt"])

    def test_queue_payload_bounds_lanes_budget_and_expiry_are_read_only(self):
        sim = engine(pending_capacity=40, pending_per_vehicle=3)
        for vehicle in sim.vehicles:
            for i in range(3):
                self.assertEqual(claim(sim, vehicle, f"fixture-{i}", lifetime=2).outcome, "admitted")
        full = view(sim)
        self.assertEqual(full["queue"]["pending_count"], 36)
        self.assertEqual(full["queue"]["lanes"], {"critical": 36})
        self.assertEqual(len(full["queue"]["pending"]), 12)
        self.assertEqual(len(full["queue"]["recent"]), 8)
        self.assertEqual(full["parameters"]["pending_capacity"], 40)
        self.assertEqual(full["queue"]["pending"][0]["kind"], "claim_request")
        self.assertNotIn("claim_authorities", full["parameters"])
        self.assertLess(len(json.dumps(full, separators=(",", ":")).encode()), 16_000)
        self.assertEqual(sim.dispatch_verification_candidates()[0].claim_id, "fixture-0")
        after = view(sim, "V01")
        self.assertEqual(after["budget"]["vehicle_used"], 1)
        self.assertEqual(after["budget"]["global_used"], 4)
        self.assertEqual(after["queue"]["totals"]["dispatched"], 4)
        sim.t = 3
        filtered = view(sim)
        self.assertEqual(filtered["queue"]["pending_count"], 0)
        self.assertEqual(filtered["queue"]["totals"]["dispatched"], 4)
        self.assertNotIn("expired", filtered["queue"]["totals"])
        self.assertEqual(len(sim.verification_scheduler.pending_vehicle_ids()), 12)
        self.assertNotEqual(filtered["queue_token"], after["queue_token"])

    def test_handover_inactive_reappearance_pause_and_reconnect(self):
        sim = engine()
        original = view(sim)
        self.assertEqual(claim(sim, "V07", "scoped", scope=ClaimScope(rsu=original["doubt"]["rsu"])).outcome, "admitted")
        self.assertEqual(claim(sim, "V07", "vehicle").outcome, "admitted")
        rsu = next(item for item in sim.rsus if item["id"] != original["doubt"]["rsu"])
        positions = {"V07": dict(x=rsu["x"], y=rsu["y"], angle=0, speed=20)}
        sim.mobility_mode = "sumo"
        sim.sumo_bridge = SimpleNamespace(step=lambda dt: positions, close=lambda: None)
        sim.step(.1)
        current = view(sim)
        self.assertEqual(current["presence_episode"], original["presence_episode"])
        self.assertEqual([item["claim_id"] for item in current["queue"]["pending"]], ["vehicle"])
        sim.set_running(False)
        self.assertFalse(view(sim)["running"])
        sim.step(.1)
        self.assertEqual(view(sim)["time"], current["time"])
        sim.set_running(True)
        position = positions.pop("V07")
        sim.step(.1)
        absent = view(sim, known_doubt=current["doubt_token"])
        self.assertFalse(absent["active"])
        self.assertIsNone(absent["doubt_token"])
        self.assertEqual(absent["queue"]["pending_count"], 0)
        positions["V07"] = position
        sim.step(.1)
        returned = view(sim)
        self.assertNotEqual(returned["presence_episode"], original["presence_episode"])

        def disconnected(_):
            raise ConnectionError("fixture")

        sim.sumo_bridge = SimpleNamespace(step=disconnected, close=lambda: None)
        sim.step(.1)
        with patch("backend.mobility.sumo.SumoBridge", return_value=SimpleNamespace(
                start=lambda: None, step=lambda dt: positions, close=lambda: None)):
            sim.set_mobility_mode("sumo")
        after = view(sim)
        self.assertEqual(after["generation"], returned["generation"])
        self.assertEqual(after["presence_episode"], returned["presence_episode"])
        self.assertFalse(after["running"])
        sim.set_mobility_mode("builtin")
        self.assertGreater(view(sim)["generation"], original["generation"])

    def test_projection_cannot_feed_measurement_or_scheduler_entry_points(self):
        sim = engine()
        claim(sim, "V07", "fixture")
        scheduler = sim.verification_scheduler
        rng = scheduler._rng.getstate()
        before = sim.verification_snapshot()
        sim.handover_times.append(-120)
        error = AssertionError("dashboard read called a runtime writer")
        with patch.object(sim.traffic_features, "snapshot", side_effect=error), \
                patch("backend.core.engine.check_motion", side_effect=error), \
                patch.object(scheduler, "observe", side_effect=error), \
                patch.object(scheduler, "dispatch", side_effect=error), \
                patch.object(scheduler, "reconcile", side_effect=error):
            for _ in range(8):
                with sim.lock:
                    sim.status()
                self.assertEqual(view(sim)["queue"]["pending_count"], 1)
        self.assertEqual(list(sim.handover_times), [-120])
        self.assertEqual(sim.verification_snapshot(), before)
        self.assertEqual(scheduler._rng.getstate(), rng)
        sim.set_config({"m2_enabled": False})
        sim.step(.1)
        self.assertEqual(list(sim.handover_times), [])

    def test_enabled_polled_and_unpolled_replays_with_same_consumer_actions(self):
        for mode in ("legacy", "adaptive"):
            with self.subTest(mode=mode):
                baseline, polled = engine(audit_probability=1, audit_seed=31), engine(audit_probability=1, audit_seed=31)
                for sim in (baseline, polled):
                    sim.set_config({"trust_mode": mode})
                    claim(sim, "V07", "initial")
                for tick in range(600):
                    if tick == 300:
                        for sim in (baseline, polled):
                            sim.set_scenario("combined")
                    baseline.step(.1)
                    polled.step(.1)
                    if tick % 5 == 0:
                        with polled.lock:
                            polled.status()
                        view(polled, "V07" if tick % 2 else "V01")
                    if tick % 10 == 0:
                        self.assertEqual(polled.dispatch_verification_candidates(),
                                         baseline.dispatch_verification_candidates())
                self.assertEqual(polled.status(), baseline.status())
                self.assertEqual(polled.simulation_report(), baseline.simulation_report())
                self.assertEqual(polled.outcomes, baseline.outcomes)
                self.assertEqual(polled.rng.getstate(), baseline.rng.getstate())
                self.assertEqual(polled.visual_rng.getstate(), baseline.visual_rng.getstate())
                self.assertEqual(polled.verification_scheduler._rng.getstate(),
                                 baseline.verification_scheduler._rng.getstate())
                self.assertEqual(polled.verification_scheduler._pending, baseline.verification_scheduler._pending)
                self.assertEqual(polled.verification_snapshot(), baseline.verification_snapshot())
                self.assertEqual(view(polled)["budget"], view(baseline)["budget"])
                for vehicle in polled.vehicles:
                    self.assertEqual(polled.latest_doubt(vehicle), baseline.latest_doubt(vehicle))
                    self.assertEqual(polled.latest_traffic_evidence(vehicle), baseline.latest_traffic_evidence(vehicle))
                self.assertGreater(dict(polled.verification_snapshot().totals)["audit_opportunities"], 0)
