"""Stage 2A feature arithmetic, retention and policy isolation."""
import json
import unittest

from backend.core.engine import SimEngine
from backend.security.m2_traffic.features import TrafficFeatures
from backend.security.m2_traffic.windows import WindowLengths


def motion(collector, now, vid="V01", *, active=True, speed=10, rsu="RSU-1",
           count=2, zone="west", handovers=0):
    collector.observe_motion(now, vid, active=active, speed_mps=speed, rsu=rsu,
                             associated_count=count, zone=zone, handovers=handovers)


def packet(collector, now, sequence, *, size=100, dst="V02", port=9000, link="V2V", delivered=True):
    return collector.observe_packet(now, sequence, {
        "source": "V01", "destination": dst, "size": size, "dst_port": port, "protocol": "UDP",
    }, link, delivered)


class TrafficWindowTests(unittest.TestCase):
    def collector(self, **options):
        collector = TrafficFeatures(["V01", "V02"], **options)
        motion(collector, 0, "V01")
        motion(collector, 0, "V02")
        return collector

    def test_volume_distribution_and_interarrival_use_actual_observations(self):
        collector = self.collector()
        packet(collector, .125, 1)
        packet(collector, .125, 2, size=200, delivered=False)
        packet(collector, .375, 3, size=300, port=5005)
        packet(collector, .875, 4, size=400, dst="RSU-1", link="V2I")
        out = collector.snapshot("V01", 1)["windows"]["short"]["outgoing"]
        self.assertEqual((out["packets"], out["bytes"], out["packets_per_second"],
                          out["bytes_per_second"], out["bits_per_second"]), (4, 1000, 4, 1000, 8000))
        self.assertEqual((out["packet_size_min_bytes"], out["packet_size_max_bytes"],
                          out["packet_size_mean_bytes"], out["packet_size_variance_bytes2"]),
                         (100, 400, 250, 12500))
        self.assertEqual(out["mean_interarrival_seconds"], .25)
        self.assertAlmostEqual(out["interarrival_variance_seconds2"], 1 / 24)
        self.assertAlmostEqual(out["burstiness_cv"], (1 / 24) ** .5 / .25)
        self.assertEqual((out["unique_peers"], out["peer_concentration"]), (2, .75))
        self.assertEqual(out["communication_counts"], {"V2V": 3, "V2I": 1})
        self.assertEqual(out["protocol_counts"], {"UDP": 4})
        self.assertEqual(out["destination_port_counts"], {9000: 3, 5005: 1})
        self.assertEqual(out["safety_packets_per_second"], 1)
        incoming = collector.snapshot("V02", 1)["windows"]["short"]["incoming"]
        self.assertEqual((incoming["packets"], incoming["bytes"]), (2, 400))

    def test_cold_empty_exact_cutoff_and_expiry(self):
        collector = self.collector(lengths=WindowLengths(1, 2, 4))
        cold = collector.snapshot("V01", 0)["windows"]["short"]
        self.assertEqual(cold["quality"], "warming_up")
        self.assertIsNone(cold["outgoing"]["packets_per_second"])
        packet(collector, .25, 1)
        packet(collector, .50, 2)
        snap = collector.snapshot("V01", 1.25)
        self.assertEqual(snap["windows"]["short"]["outgoing"]["packets"], 1)
        self.assertIsNone(snap["windows"]["short"]["outgoing"]["mean_interarrival_seconds"])
        self.assertEqual(snap["windows"]["medium"]["outgoing"]["packets"], 2)
        self.assertIsNone(snap["outgoing_rate_change"]["short_vs_medium_fraction"])
        quiet = collector.snapshot("V01", 2.0)
        self.assertEqual(quiet["windows"]["short"]["outgoing"]["packets_per_second"], 0)
        self.assertEqual(quiet["outgoing_rate_change"]["short_vs_medium_fraction"], -1)
        expired = collector.snapshot("V01", 5)
        for window in expired["windows"].values():
            self.assertEqual(window["outgoing"]["packets_per_second"], 0)
            self.assertIsNone(window["outgoing"]["peer_concentration"])

    def test_observation_sequence_and_simulation_time_are_monotonic(self):
        collector = self.collector()
        self.assertTrue(packet(collector, .25, 1))
        self.assertFalse(packet(collector, .25, 1))
        self.assertFalse(packet(collector, .125, 2))
        self.assertTrue(packet(collector, .25, 2))
        read = collector.snapshot("V01", .25)["windows"]["short"]["outgoing"]
        self.assertEqual(read["packets"], 2)
        self.assertEqual(read["interarrival_variance_seconds2"], 0)
        self.assertIsNone(read["burstiness_cv"])
        with self.assertRaises(ValueError):
            collector.snapshot("V01", .2)

    def test_capacity_loss_is_explicit_and_snapshot_reads_do_not_split_buckets(self):
        collector = self.collector(capacity=2)
        packet(collector, .125, 1)
        collector.snapshot("V01", .125)
        packet(collector, .125, 2)
        packet(collector, .25, 3)
        self.assertEqual(collector.snapshot("V01", .25)["windows"]["short"]["outgoing"]["packets"], 3)
        for i in range(4, 1_004):
            packet(collector, i / 128, i)
        snap = collector.snapshot("V01", 1_003 / 128)["windows"]["short"]
        self.assertEqual(snap["quality"], "truncated")
        self.assertIsNone(snap["outgoing"]["packets_per_second"])
        self.assertTrue(all(len(window.buckets) <= 2
                            for window in collector.vehicles["V01"].outgoing.windows.values()))
        self.assertEqual(collector.snapshot("V01", 10)["windows"]["short"]["quality"], "complete")

    def test_handover_retains_window_and_departure_breaks_motion_history(self):
        collector = self.collector()
        packet(collector, .25, 1)
        motion(collector, .5, speed=13, zone="east", rsu="RSU-2", count=1, handovers=1)
        collector.observe_elevation(.5, "V01", True)
        collector.observe_elevation(1, "V01", True)
        state = collector.snapshot("V01", 1)
        self.assertEqual(state["motion"]["acceleration_mps2"], 6)
        self.assertEqual((state["motion"]["zone"], state["motion"]["rsu"]), ("east", "RSU-2"))
        self.assertEqual(state["windows"]["short"]["handovers"], 1)
        self.assertEqual(state["windows"]["short"]["outgoing"]["packets"], 1)
        self.assertEqual(state["elevated_seconds"], .5)
        collector.observe_elevation(1.25, "V01", False)
        self.assertEqual(collector.snapshot("V01", 1.25)["elevated_seconds"], 0)
        motion(collector, 1.5, active=False)
        away = collector.snapshot("V01", 1.5)
        self.assertIsNone(away["motion"])
        self.assertIsNone(away["windows"]["short"]["outgoing"]["packets"])
        motion(collector, 1.75, speed=1, handovers=1)
        reentered = collector.snapshot("V01", 2)
        self.assertEqual(reentered["windows"]["short"]["quality"], "warming_up")
        self.assertIsNone(reentered["motion"]["acceleration_mps2"])
        self.assertIsNone(reentered["elevated_seconds"])
        self.assertEqual(reentered["windows"]["short"]["handovers"], 0)

    def test_window_configuration_is_finite_ordered_and_bounded(self):
        for lengths in ((0, 5, 30), (1, 1, 30), (1, 5, 121), (float("nan"), 5, 30), (True, 5, 30)):
            with self.subTest(lengths=lengths), self.assertRaises(ValueError):
                WindowLengths(*lengths)


class EngineTrafficFeatureTests(unittest.TestCase):
    def test_m3_hooks_reuse_validation_and_distinguish_unavailable_duplicates(self):
        for mode in ("legacy", "adaptive"):
            with self.subTest(mode=mode):
                sim = SimEngine(traffic_windows=WindowLengths())
                sim.set_config({"trust_mode": mode})
                sim.t = .25
                payload = json.dumps(dict(vehicle_id="V07", x=10, y=10, speed=0, timestamp=.25)).encode()
                sim.receive_safety_message("V07", payload)
                sim.receive_safety_message("V07", payload)
                sim.receive_safety_message("V07", b"bad")
                sim.receive_safety_message("V02", payload)
                report = sim.traffic_snapshot("V07")["windows"]["short"]["safety"]
                self.assertAlmostEqual(report["malformed_ratio"], 1 / 3)
                self.assertEqual(report["controller_observations"], 3)
                if mode == "adaptive":
                    self.assertAlmostEqual(report["duplicate_ratio"], .5)
                    self.assertEqual(report["scored_observations"], 1)
                else:
                    self.assertIsNone(report["duplicate_ratio"])
                    self.assertEqual(report["scored_observations"], 2)
                flags = sim.traffic_snapshot("V02")["windows"]["short"]["safety"]
                self.assertEqual(flags["counts"], {"identity_rejected": 1})

    def test_mitigation_replay_is_identical_with_collection_enabled(self):
        def run(mode, collect):
            engine = SimEngine(seed=14, traffic_windows=WindowLengths() if collect else None)
            if mode == "adaptive":
                engine.set_config({"trust_mode": mode})
            engine.set_scenario("combined")
            stages = set()
            for step in range(600):
                engine.step(.1)
                stages.add(engine.vehicles[engine.attacker].m2_stage)
                if collect and step == 199:
                    engine.traffic_snapshot("V07")  # Inspection must not affect later results.
            return engine, stages

        for mode in ("legacy", "adaptive"):
            with self.subTest(mode=mode):
                before, stages = run(mode, False)
                after, observed_stages = run(mode, True)
                self.assertEqual(stages, {"NORMAL", "METER", "BLOCK"})
                self.assertEqual(observed_stages, stages)
                self.assertEqual(before.status(), after.status())
                self.assertEqual(before.simulation_report(), after.simulation_report())
                snapshot = after.traffic_snapshot("V07")
                self.assertEqual(snapshot, run(mode, True)[0].traffic_snapshot("V07"))
                self.assertGreater(snapshot["windows"]["long"]["outgoing"]["packets"], 0)
                self.assertIsNone(before.traffic_snapshot("V07"))
                after.reset()
                self.assertEqual(after.traffic_snapshot("V07")["windows"]["long"]["outgoing"]["packets"], 0)
