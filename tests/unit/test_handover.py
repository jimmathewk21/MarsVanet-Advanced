from dataclasses import replace
from time import monotonic, sleep
import unittest
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.core.handover import Completion, HandoverController
from backend.security.intelligence import IntelligenceKey, RSUIntelligenceCache
from backend.security.intelligence_transport import LoopbackPublisher
from backend.security.m4.transport import encode_wire
from backend.security.stage5.evidence import Settings
from tests.unit.test_m4_live_verification import capture_from, deliver_claim, grant, make_live, obstruction_sensor
from tests.unit.test_m4_messages import message, wire


def place(engine, vehicle, rsu):
    point = next(entry for entry in engine.rsus if entry["id"] == rsu)
    vehicle.x, vehicle.y = point["x"], point["y"]
    engine._associate()


class HandoverTest(unittest.TestCase):
    def setUp(self):
        self.engine = SimEngine(seed=14, mobility_model="lane_v2")
        self.engine.set_config({"loss_probability": 0})
        self.control = HandoverController(self.engine)
        self.vehicle = self.engine.vehicles["V01"]
        self.reader = object()
        self.key = IntelligenceKey("V01", "serving")
        place(self.engine, self.vehicle, "RSU-1")

    def begin(self, **kwargs):
        return self.control.begin(self.control.ownership(self.vehicle.id), self.reader, **kwargs)

    def read(self, cache):
        return cache.read(self.reader, self.key, classification="serving")

    def test_overlap_rapid_return_disconnect_and_run_fences(self):
        original = self.begin()
        cached = self.control.deliver_local(original)
        self.assertIsNotNone(self.read(cached))
        self.vehicle.x, self.vehicle.y = 565, 185  # RSU-2 is 5 m closer, within hysteresis
        self.engine._associate()
        self.assertTrue(self.control.is_current(original.ownership))
        place(self.engine, self.vehicle, "RSU-2")
        incoming = self.begin()
        self.assertIs(incoming, self.begin())
        self.assertIsNone(self.control.begin(incoming.ownership, object()))
        self.assertIsNone(self.control.begin(original.ownership, self.reader))
        self.assertIsNone(self.read(cached))
        self.assertEqual(self.control.poll(original), "STALE_OWNERSHIP")
        place(self.engine, self.vehicle, "RSU-1")
        returned = self.begin()
        self.assertNotEqual(returned.ownership.epoch, original.ownership.epoch)
        self.assertEqual(self.control.poll(incoming), "STALE_OWNERSHIP")
        self.assertIsNone(self.control.grant(original))
        self.vehicle.mobility_active = False
        self.engine._associate()
        self.assertIsNone(self.begin())
        self.assertEqual(self.control.poll(returned), "STALE_OWNERSHIP")
        self.vehicle.mobility_active = True
        self.engine._associate()
        restored = self.begin()
        self.assertGreater(restored.ownership.epoch, returned.ownership.epoch)
        self.engine.reset()
        self.assertIsNone(self.control.begin(restored.ownership, self.reader))
        self.assertEqual(self.control.poll(restored), "STALE_OWNERSHIP")

    def test_meter_block_safety_and_rsu_scoped_policy(self):
        engine, vehicle = self.engine, self.vehicle
        engine.upsert_rule({"source": vehicle.id, "traffic": "TELEMETRY", "rsu": "RSU-1", "action": "DROP"})
        vehicle.reputation = .37
        vehicle.m2_stage, vehicle.meter_expires = "METER", 9.
        buckets = {("m2", "m2"): {"tokens": 250., "rate": 500, "at": 0.},
                   ("m3", "m3"): {"tokens": 50., "rate": 128, "at": 0.}}
        vehicle.meter_buckets.update(buckets)
        detector = vehicle.detector
        initial = self.begin()
        self.control.deliver_local(initial)
        self.assertEqual(self.control.poll(initial).policy[0][1], "DROP")
        place(engine, vehicle, "RSU-2")
        handover = self.begin()
        cache = self.control.deliver_local(handover)
        self.assertEqual(self.read(cache).values[1:5], (.37, None, "METER", 9.))
        completed = self.control.poll(handover)
        self.assertIsInstance(completed, Completion)
        self.assertEqual(tuple(row[1] for row in completed.policy), ("METER", "METER", "ALLOW"))
        transition = handover.association
        self.assertLessEqual(transition.triggered_ns, transition.transfer_initiated_ns)
        self.assertLessEqual(transition.transfer_initiated_ns, transition.fenced_ns)
        self.assertLessEqual(transition.fenced_ns, handover.sync_started_ns)
        self.assertLessEqual(handover.sync_started_ns, completed.intelligence_ns)
        self.assertLessEqual(completed.intelligence_ns, completed.policy_ready_ns)
        self.assertIs(completed, self.control.poll(handover))
        self.assertIsNone(self.control.deliver_local(handover))
        self.assertIs(vehicle.detector, detector)
        for key, bucket in buckets.items():
            self.assertIs(vehicle.meter_buckets[key], bucket)
        engine._send(vehicle.id, engine.victim, "TELEMETRY", 100)
        self.assertEqual(engine.last_decisions[vehicle.id]["outcome"], "RATE_LIMIT")
        self.assertEqual(buckets[("m2", "m2")]["tokens"], 250.)
        engine.set_config({"m2_monitored_rsu": "RSU-2"})
        vehicle.blocked_until = 7.
        place(engine, vehicle, "RSU-3")
        outside = self.begin()
        self.control.deliver_local(outside)
        self.assertEqual(self.control.poll(outside).policy[1][1], "METER")  # only M3
        place(engine, vehicle, "RSU-2")
        blocked = self.begin()
        self.control.deliver_local(blocked)
        self.assertEqual(self.control.poll(blocked).policy[1], ("UDP_FLOOD", "DROP", "m2-block:V01"))
        self.assertFalse(engine._send(vehicle.id, engine.victim, "UDP_FLOOD", 100))
        self.assertEqual(engine.last_decisions[vehicle.id]["outcome"], "M2_TEMP_BLOCK")
        self.assertTrue(engine._send(vehicle.id, engine.victim, "SAFETY", 100))
        self.assertEqual((vehicle.blocked_until, vehicle.meter_expires), (7., 9.))

    def test_missing_expired_conflicting_and_recovered_intelligence(self):
        self.vehicle.blocked_until = .5
        original = self.begin()
        self.assertEqual(self.control.poll(original), "WAITING_FOR_INTELLIGENCE")
        with patch.object(RSUIntelligenceCache, "admit", return_value="CONFLICT"):
            self.assertIsNone(self.control.deliver_local(original))
        self.assertEqual(self.control.poll(original), "ADMISSION_FAILED")
        retry = self.begin(retry=original)
        self.assertEqual(retry.ownership, original.ownership)
        self.control.deliver_local(retry)
        self.engine.t = .5
        self.assertEqual(self.control.poll(retry), "EXPIRED_INTELLIGENCE")
        fresh = self.begin(retry=retry)
        self.assertEqual(self.read(self.control.deliver_local(fresh)).values[3], "NORMAL")
        self.vehicle.reputation = .8
        self.assertEqual(self.control.poll(fresh), "INTELLIGENCE_CHANGED")
        expired_grant = self.begin(retry=fresh)
        self.engine.t += 2.
        self.assertIsNone(self.control.deliver_local(expired_grant))
        self.assertEqual(self.control.poll(expired_grant), "MISSING_INTELLIGENCE")
        final = self.begin(retry=expired_grant)
        self.control.deliver_local(final)
        self.assertIsInstance(self.control.poll(final), Completion)
        self.assertEqual(self.vehicle.blocked_until, .5)

    def test_physical_similarity_does_not_transfer_logical_identity(self):
        self.engine.set_config({"trust_mode": "adaptive"})
        self.engine._associate()
        old = self.begin()
        trust = self.vehicle.adaptive_trust
        place(self.engine, self.vehicle, "RSU-2")
        other = self.engine.vehicles["V02"]
        place(self.engine, other, "RSU-2")
        self.assertIs(self.vehicle.adaptive_trust, trust)
        self.assertIsNot(other.adaptive_trust, trust)
        self.assertIsNone(self.control.begin(replace(old.ownership, subject="unknown"), self.reader))
        fresh = self.begin()
        snapshot = self.control.deliver_local(fresh)
        self.assertIsNone(snapshot.read(self.reader, IntelligenceKey(other.id, "serving"), classification="serving"))
        self.assertEqual(self.read(snapshot).values[1:3], (trust.score, trust.confidence))

    def test_authenticated_transport_unavailable_and_new_stream_recovery(self):
        first = self.begin()
        with LoopbackPublisher(self.control.grant(first)) as old_link:
            self.assertTrue(self.control.offer(first, old_link))
            place(self.engine, self.vehicle, "RSU-2")
            second = self.begin()
            self.assertFalse(self.control.offer(first, old_link))
            self.assertFalse(self.control.offer(second, old_link))
        self.assertEqual(self.control.poll(first), "STALE_OWNERSHIP")
        with LoopbackPublisher(self.control.grant(second)) as link:
            self.assertTrue(self.control.offer(second, link))
        self.assertEqual(self.control.poll(second), "TRANSPORT_UNAVAILABLE")
        retry = self.begin(retry=second)
        with LoopbackPublisher(self.control.grant(retry)) as link:
            self.assertTrue(self.control.offer(retry, link))
            deadline = monotonic() + 5
            outcome = self.control.poll(retry)
            while outcome == "WAITING_FOR_INTELLIGENCE" and monotonic() < deadline:
                sleep(.001)
                outcome = self.control.poll(retry)
            self.assertIsInstance(outcome, Completion)
            self.assertGreater(outcome.frame_bytes, outcome.application_bytes)

    def test_duplicate_claim_and_m4_advisory_across_rsus(self):
        engine = make_live(stage5_settings=Settings())
        sensor = obstruction_sensor()
        capture = capture_from(engine, sensor, "V02")
        capture_from(engine, sensor, "V03")
        replay = wire(message(engine, semantic="emergency_claim"))
        claim = deliver_claim(engine)
        self.assertIsNotNone(grant(engine, claim))
        engine.step(.1)
        admitted = engine.application_claim(claim.key)
        controller = HandoverController(engine)
        vehicle = engine.vehicles["V01"]
        original = controller.ownership(vehicle.id)
        candidate = engine.stage5_component_result(original.rsu, vehicle.id)
        self.assertIsNotNone(candidate)
        target = next(rsu["id"] for rsu in engine.rsus if rsu["id"] != vehicle.rsu)
        place(engine, vehicle, target)
        self.assertFalse(controller.is_current(original))
        duplicate = engine.send_application_message(vehicle.id, target, replay)
        self.assertIs(engine.application_claim(claim.key), admitted)
        self.assertEqual(duplicate.status, "duplicate")
        witness = engine.vehicles["V02"]
        witness_target = next(rsu["id"] for rsu in engine.rsus if rsu["id"] != witness.rsu)
        place(engine, witness, witness_target)
        before = engine.passive_evidence(claim.key).usable
        result = engine.send_observation(witness.id, witness_target, encode_wire(capture))
        self.assertEqual(result.status, "duplicate")
        self.assertEqual(engine.passive_evidence(claim.key).usable, before)
        engine.stage5.presence(engine, 0.)  # the same presence update used after a mobility tick
        self.assertIsNone(engine.stage5_component_result(original.rsu, vehicle.id))
        self.assertIs(engine.stage5_component_result(target, vehicle.id), candidate)
        current = controller.begin(controller.ownership(vehicle.id), self.reader, extras=("m4", "candidate"))
        cache = controller.deliver_local(current)
        advisory = IntelligenceKey(vehicle.id, "m4")
        self.assertEqual(cache.read(self.reader, advisory, classification="advisory").values, ("CORROBORATED",))
        self.assertIsNone(cache.read(self.reader, advisory, classification="serving"))
        shadow = cache.read(self.reader, IntelligenceKey(vehicle.id, "candidate"), classification="research")
        self.assertEqual(shadow.values, (candidate.score, candidate.confidence, candidate.outcome))
        self.assertEqual(shadow.evidence.observed_at, candidate.updated_at)
        self.assertIsInstance(controller.poll(current), Completion)
