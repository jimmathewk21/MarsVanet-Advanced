import json
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.storage.trust_profiles import FALLBACK, load_local_catalog, publish_profiles, read_catalog, synthetic_profiles


class AdaptiveTrustTests(unittest.TestCase):
    def setUp(self):
        self.sim = SimEngine(seed=14)
        self.vehicle = self.sim.vehicles["V07"]
        self.vehicle.x, self.vehicle.y = 200, 220
        self.sim.set_config({"trust_mode": "adaptive"})
        self.trust = self.vehicle.adaptive_trust

    def send(self, now, *, timestamp=None, speed=0, x=200):
        self.sim.t = now
        return self.sim.receive_safety_message("V07", json.dumps({
            "vehicle_id": "V07", "timestamp": now if timestamp is None else timestamp,
            "x": x, "y": 220, "speed": speed,
        }).encode())

    def test_initial_prior_confidence_and_policy_confirmation(self):
        self.assertEqual((self.trust.score, self.trust.confidence), (.70, 0))
        self.assertEqual(self.sim._m3_policy(self.vehicle), (None, "PROVISIONAL"))
        self.assertFalse(self.send(1, speed=100).consistent)
        self.assertAlmostEqual(self.trust.score, .70 - .16 * .8)
        self.assertEqual(self.sim._m3_policy(self.vehicle), (None, "SUSPICIOUS"))
        self.assertFalse(self.send(2, speed=100).consistent)
        self.assertEqual(self.trust.classification, "CONFIRMED_INCONSISTENT")
        self.assertEqual(self.sim._m3_policy(self.vehicle), (500, "LIGHT_THROTTLE"))

    def test_duplicate_invalid_and_peer_copy_do_not_count(self):
        self.assertTrue(self.send(1).consistent)
        self.assertIsNone(self.send(2, timestamp=1, speed=100))
        self.assertIsNone(self.send(2, timestamp=9999))
        self.assertFalse(self.send(2, speed=100).consistent)
        self.assertIsNone(self.send(3, timestamp=2, speed=100))
        self.sim._associate()
        self.vehicle.speed = 0
        with patch.object(self.sim, "_send", return_value=True) as deliver:
            self.sim._send_safety(self.vehicle, False, timestamp=2.5)
        self.assertEqual(deliver.call_count, 2)
        self.assertEqual(self.sim.totals["observed_safety"], 3)
        self.assertEqual(self.sim.totals["invalid_safety"], 1)
        self.assertEqual(self.sim.totals["duplicate_safety"], 2)
        self.assertAlmostEqual(self.trust.confidence, .2)

    def test_recovery_requires_k_elapsed_and_rate_budget(self):
        self.sim.set_config({"trust_recovery_seconds": .5, "trust_recovery_rate": .01})
        for n in range(1, 11):
            self.send(n / 100)
        self.assertEqual(self.trust.score, .70)
        self.assertAlmostEqual(self.trust.confidence, .1)
        self.send(.6)
        self.assertEqual(self.trust.score, .70)
        self.send(4)
        self.assertEqual(self.trust.score, .70)
        self.send(4.01)
        self.assertAlmostEqual(self.trust.score, .74)
        self.assertEqual(self.trust.streak, 0)
        self.send(10)
        self.assertAlmostEqual(self.trust.score, .74)
        self.send(10.1, speed=100)
        self.assertEqual(self.trust.streak, 0)
        self.assertIsNone(self.trust.streak_started)

    def test_region_and_rsu_changes_preserve_score_and_confidence(self):
        self.sim._associate()
        old_rsu = self.vehicle.rsu
        self.send(1)
        for x in (550, 549, 550, 549, 800):
            self.vehicle.x = x
            self.sim._associate()
        self.assertNotEqual(old_rsu, self.vehicle.rsu)
        self.assertEqual((self.trust.score, self.trust.confidence, self.trust.initial_prior), (.70, .10, .70))
        self.assertIs(self.vehicle.adaptive_trust, self.trust)
        self.send(2, speed=100, x=200)
        self.assertEqual(self.trust.latest["zone"], "east")
        self.assertEqual(self.trust.latest["profile_version"], 1)
        self.assertAlmostEqual(self.trust.score, .70 - .20 * .8)

    def test_modes_isolate_evidence_and_reset_preserves_catalog(self):
        self.send(1, speed=100)
        previous_score = self.trust.score
        self.sim.set_config({"trust_mode": "legacy"})
        self.assertEqual(self.vehicle.reputation, 1)
        self.send(2, speed=100)
        self.assertAlmostEqual(self.vehicle.reputation, .84)
        self.sim.set_config({"trust_mode": "adaptive"})
        self.assertEqual(self.trust.score, previous_score)
        self.assertIsNone(self.send(3, timestamp=1, speed=100))
        snapshot = self.sim.reset()
        self.assertEqual(snapshot["config"]["trust_mode"], "adaptive")
        self.assertTrue(all(v["adaptive_trust"]["classification"] == "PROVISIONAL" for v in snapshot["vehicles"]))

    def test_m1_m2_and_adaptive_m3_share_the_existing_pipeline(self):
        self.send(1, speed=100)
        self.send(2, speed=100)
        self.send(3, speed=100)
        v = self.vehicle
        v.m2_stage, v.meter_expires = "METER", 20
        from backend.security.m1_static.rules import packet_for
        packet = packet_for(v.id, self.sim.victim, "UDP_FLOOD", 1024, v.rsu)
        plan = self.sim._policy_plan(packet)
        self.assertEqual({meter["owner"] for meter in plan["meters"]}, {"m2", "m3"})
        self.assertEqual(plan["meter_rate_kbps"], 200)
        self.assertEqual(self.sim._policy_plan(packet_for(v.id, self.sim.victim, "SAFETY", 220, v.rsu))["action"], "ALLOW")
        v.blocked_until = self.sim.t + 10
        self.assertEqual(self.sim._policy_plan(packet)["reason"][:2], "M2")
        self.sim.upsert_rule({"source": v.id, "traffic": "UDP_FLOOD", "action": "DROP", "label": "Test drop"})
        self.assertIn("static DROP", self.sim._policy_plan(packet)["reason"])

    def test_confirmed_state_releases_on_reward_without_resetting_m2(self):
        self.send(0, speed=100)
        self.send(.1, speed=100)
        self.assertTrue(self.trust.confirmed)
        self.vehicle.m2_stage = "METER"
        for now in range(1, 25):
            self.send(now)
        self.assertFalse(self.trust.confirmed)
        self.assertGreaterEqual(self.trust.score, .60)
        self.assertIsNone(self.sim._m3_policy(self.vehicle)[0])
        self.assertEqual(self.vehicle.m2_stage, "METER")

    def test_seeded_adaptive_replay(self):
        def replay():
            engine = SimEngine(seed=19)
            engine.set_config({"trust_mode": "adaptive"})
            engine.set_scenario("combined")
            for _ in range(300):
                engine.step(.1)
            return engine.simulation_report()
        self.assertEqual(replay(), replay())

    def test_config_validation_is_atomic(self):
        for bad in ({"trust_mode": "unknown"}, {"trust_recovery_seconds": 0},
                    {"trust_recovery_rate": float("nan")}, {"trust_confidence_gain": 1.1}):
            config = self.sim.config.copy()
            with self.assertRaises(ValueError):
                self.sim.set_config(bad)
            self.assertEqual(self.sim.config, config)


class ProfileTests(unittest.TestCase):
    def test_bounds_and_synthetic_provenance(self):
        p = synthetic_profiles(100)[0]
        for change in ({"alpha": .009}, {"alpha": .331}, {"beta": .019},
                       {"beta": .251}, {"prior": .49}, {"prior": .96},
                       {"confidence": 1.1}, {"k": 0}, {"k": 1.5}, {"xmax": 0},
                       {"source": "unlabeled"}, {"expires_at": 99}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(p, **change)

    def test_round_trip_invalid_stale_and_out_of_map_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "regional.sqlite3"
            fresh = load_local_catalog(path)
            self.assertEqual(len(fresh.profiles), 2)
            west, _ = fresh.lookup(549, 200)
            self.assertEqual(west.zone, "west")
            self.assertEqual(fresh.lookup(550, 200)[0].zone, "east")
            self.assertEqual(fresh.lookup(-1, 220)[0], FALLBACK)
            self.assertEqual(read_catalog(path, as_of=west.expires_at).lookup(0, 0)[0], FALLBACK)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("UPDATE regional_profiles SET xmax = xmin WHERE zone = 'west'")
            with self.assertRaises(ValueError):
                read_catalog(path, as_of=fresh.as_of)
            fallback, reason = load_local_catalog(path).lookup(200, 220)
            self.assertEqual(fallback, FALLBACK)
            self.assertIn("validated", reason)

    def test_publish_rolls_back_if_insert_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "regional.sqlite3"
            old = synthetic_profiles(100)
            publish_profiles(path, old, as_of=100)
            with self.assertRaises(ValueError):
                publish_profiles(path, [replace(old[0], alpha=.10)], as_of=100)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("""CREATE TRIGGER reject_west BEFORE INSERT ON regional_profiles
                           WHEN NEW.zone = 'west' BEGIN SELECT RAISE(ABORT, 'test fault'); END""")
            newer = [replace(p, version=2) for p in reversed(old)]
            with self.assertRaises(sqlite3.IntegrityError):
                publish_profiles(path, newer, as_of=100)
            self.assertEqual(read_catalog(path, as_of=100).profiles, tuple(reversed(old)))


if __name__ == "__main__":
    unittest.main()
