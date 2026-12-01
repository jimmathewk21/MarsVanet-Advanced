"""Read-only dashboard projection, including vehicle and experiment lifecycles."""
from types import SimpleNamespace
import unittest

from backend.api.m2_traffic import traffic_view
from backend.core.engine import SimEngine
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.windows import WindowLengths


def observed_engine(**kwargs):
    return SimEngine(traffic_windows=WindowLengths(), baseline_settings=BaselineSettings(),
                     evidence_settings=EvidenceSettings(), **kwargs)


class TrafficDashboardTests(unittest.TestCase):
    def read(self, sim, vehicle="V07"):
        with sim.lock:
            return traffic_view(sim, vehicle, None, None)

    def test_handover_departure_and_reappearance_hide_prior_sample(self):
        sim = observed_engine()
        for _ in range(50):
            sim.step(.1)
        original = self.read(sim)
        self.assertEqual(original["sample_status"], "available")

        # Use the normal provider step path with controlled positions.
        rsu = next(r for r in sim.rsus if r["id"] != original["context"]["rsu"])
        positions = {"V07": dict(x=rsu["x"], y=rsu["y"], angle=0, speed=20)}
        sim.mobility_mode = "sumo"
        sim.sumo_bridge = SimpleNamespace(step=lambda dt: positions)
        sim.step(.1)
        handover = self.read(sim)
        self.assertEqual(handover["context"]["rsu"], rsu["id"])
        self.assertEqual(handover["sample_status"], "context_transition")
        self.assertIsNone(handover["sample_token"])
        self.assertNotIn("sample", handover)
        self.assertIn("raw", handover)

        position = positions.pop("V07")
        sim.step(.1)
        absent = self.read(sim)
        self.assertEqual(absent["sample_status"], "vehicle_unavailable")
        self.assertIsNone(absent["raw_token"])
        positions["V07"] = position
        sim.step(.1)
        returned = self.read(sim)
        self.assertEqual(returned["sample_status"], "awaiting_observation")
        self.assertEqual(returned["raw"]["windows"]["short"]["observed_seconds"], 0)
        self.assertNotEqual(returned["raw_token"], original["raw_token"])
        for _ in range(52):
            sim.step(.1)
        self.assertEqual(self.read(sim)["sample_status"], "available")

    def test_stale_sample_is_never_returned(self):
        sim = observed_engine()
        for _ in range(50):
            sim.step(.1)
        original = self.read(sim)
        self.assertIn("sample", original)
        sim.t += 6
        stale = self.read(sim)
        self.assertEqual(stale["sample_status"], "stale_evidence")
        self.assertIsNone(stale["sample_token"])
        self.assertNotIn("sample", stale)

    def test_polling_preserves_report_detector_and_evidence_replay(self):
        for mode, mobility in (("legacy", "legacy"), ("adaptive", "lane_v2")):
            with self.subTest(mode=mode):
                reference, polled = (observed_engine(mobility_model=mobility) for _ in range(2))
                for sim in (reference, polled):
                    if mode == "adaptive":
                        sim.set_config({"trust_mode": mode})
                    sim.set_scenario("combined")
                for i in range(600):
                    reference.step(.1)
                    polled.step(.1)
                    if i % 5 == 0:
                        self.read(polled, "V07" if i % 2 else "V01")
                    if i % 50 == 49:
                        self.assertEqual(polled.latest_traffic_evidence("V07"),
                                         reference.latest_traffic_evidence("V07"))
                self.assertEqual(polled.status(), reference.status())
                self.assertEqual(polled.simulation_report(), reference.simulation_report())
