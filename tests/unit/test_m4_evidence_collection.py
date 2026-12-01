from dataclasses import asdict, replace
import unittest
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.security.m4.claims import LaneScope
from backend.security.m4.collection import CollectionSettings
from backend.security.m4.ingress import ApplicationSettings
from backend.security.m4.messages import APPLICATION_PORT, decode_wire
from backend.security.m4.observations import EvidenceScope, Reading, SensorPose, parse_capture
from backend.security.m4.transport import (MAX_OBSERVATION_BYTES, QUERY_SCHEMA, WitnessQuery, decode_query,
                                          decode_reply, encode_wire)
from research.synthetic_m4.environment import ObstructionEvent, SyntheticEnvironment
from research.synthetic_m4.sensing import SensorSettings, SyntheticSensor
from tests.unit.test_m4_messages import message, wire

AREA = LaneScope("marsnet_map_m", "road-a", "lane-1", (10., 20., 30., 40.))
OBSTRUCTION = replace(AREA, bounds=(14., 22., 18., 26.))
NEARBY = replace(AREA, bounds=(22., 24., 26., 28.))
TEST_SENSOR = SensorSettings(range_m=1000, field_of_view=360, maximum_delay=0,
                             false_detection_probability=0, missed_detection_probability=0, uncertainty_m=0)


def make_sensor(events=(), **settings):
    return SyntheticSensor(SyntheticEnvironment(events), settings=replace(TEST_SENSOR, **settings))


def issue_claim(sim, source="V01", area=AREA, claim_id="c1", semantic="factual_claim"):
    data = message(sim, source, claim_id, semantic=semantic)
    data["payload"]["scope"] = asdict(area)
    result = sim.send_application_message(source, sim.vehicles[source].rsu, wire(data))
    assert result.status == "accepted", result
    return result.claim


def query_for(sim, claim, witness, *, query_id="q1", investigation="demo", delay=.5):
    return WitnessQuery(QUERY_SCHEMA, sim.traffic_generation, query_id, investigation, witness,
                        sim.application_episode(witness), EvidenceScope.from_claim(claim), ("captures",), sim.t + delay)


class SyntheticObservationTests(unittest.TestCase):
    def test_synthetic_event_lifecycle_and_nearby_extents(self):
        with self.assertRaises(ValueError):
            ObstructionEvent("invalid", AREA, 2, 1)
        a, b = ObstructionEvent("a", OBSTRUCTION, 1, 2), ObstructionEvent("b", NEARBY, 1.5, 3)
        world = SyntheticEnvironment((a, b))
        self.assertEqual(world.visible_extents(AREA, 0), ())
        self.assertEqual(world.visible_extents(AREA, 1), (OBSTRUCTION,))
        self.assertEqual(world.visible_extents(AREA, 1.5), (OBSTRUCTION, NEARBY))
        self.assertEqual(world.visible_extents(AREA, 2), (NEARBY,))
        self.assertEqual(world.visible_extents(AREA, 3), ())
        with self.assertRaises(ValueError):
            SyntheticEnvironment((a, a))
        with self.assertRaises(ValueError):
            SyntheticEnvironment(tuple(ObstructionEvent(str(i), AREA, 1, 2) for i in range(33)))

    def test_range_heading_visibility_occlusion_and_false_or_missed_detection(self):
        pose = SensorPose(0, "V02", 2, 0, (0., 26., 0.))
        event = ObstructionEvent("truth-a", OBSTRUCTION, 0, 2)
        sensor = make_sensor((event,), range_m=40, field_of_view=120)
        direct = sensor.sample(pose, AREA)
        self.assertEqual(direct.reading, Reading.OBSTRUCTION)
        for absent in (sensor.sample(replace(pose, position=(0., 26., 180.)), AREA),
                       sensor.sample(replace(pose, position=(-80., 26., 0.)), AREA),
                       sensor.sample(pose, AREA, visibility=.1), sensor.sample(pose, AREA, occluded=True)):
            self.assertFalse(absent.coverage.capable)
            self.assertEqual(absent.reading, Reading.UNKNOWN)
        missed = make_sensor((event,), missed_detection_probability=1).sample(pose, AREA)
        self.assertTrue(missed.coverage.capable)
        self.assertEqual(missed.reading, Reading.UNKNOWN)
        false_positive = make_sensor(false_detection_probability=1).sample(pose, AREA)
        self.assertEqual(false_positive.reading, Reading.OBSTRUCTION)
        clear = sensor.sample(replace(pose, at=2), AREA)
        self.assertTrue(clear.coverage.capable)
        self.assertEqual(clear.reading, Reading.CHECKED_CLEAR)
        unsurveyed = make_sensor((event, ObstructionEvent("b", NEARBY, 0, 2))).sample(pose, AREA)
        self.assertEqual(unsurveyed.reading, Reading.UNKNOWN)

    def test_hidden_truth_identity_has_no_effect_on_capture_contract(self):
        pose = SensorPose(0, "V02", 2, 0, (0., 20., 0.))
        a = make_sensor((ObstructionEvent("hidden-a", OBSTRUCTION, 0, 2),), maximum_delay=.25)
        b = make_sensor((ObstructionEvent("hidden-b", OBSTRUCTION, 0, 2),), maximum_delay=.25)
        capture = a.sample(pose, AREA)
        self.assertEqual(capture, b.sample(pose, AREA))
        data = encode_wire(capture)
        for forbidden in (b"hidden-a", b"event_id", b"attacker", b"scenario", b"ground_truth"):
            self.assertNotIn(forbidden, data)
        value = decode_wire(data, MAX_OBSERVATION_BYTES)
        self.assertEqual(parse_capture(value), capture)
        for name in ("event_id", "attacker", "scenario", "ground_truth"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                parse_capture(dict(value, **{name: "forbidden"}))
        value["schema"] = "marsnet.observation.v2"
        with self.assertRaises(ValueError):
            parse_capture(value)


class EvidenceCollectionTests(unittest.TestCase):
    def make_sim(self, settings=CollectionSettings()):
        sim = SimEngine(application_settings=ApplicationSettings(), collection_settings=settings)
        sim.set_config({"loss_probability": 0})
        return sim

    def capture(self, sim, sensor, source, area=AREA, **options):
        capture = sensor.sample(sim.sensor_pose(source), area, **options)
        self.assertEqual(sim.retain_sensor_capture(capture), "accepted")
        return capture

    def report(self, sim, capture, source=None, *, relay=False):
        source = source or capture.key.source_id
        return sim.send_observation(source, sim.vehicles[source].rsu, encode_wire(capture), relay=relay)

    def send_query(self, sim, claim, query):
        return sim.send_witness_query(sim.vehicles[query.witness_id].rsu, claim.key, encode_wire(query))

    def send_reply(self, sim, reply, source=None):
        source = source or reply.responder_id
        return sim.send_witness_reply(source, sim.vehicles[source].rsu, encode_wire(reply))

    def test_passive_two_independent_observations_exist_before_claim(self):
        sim = self.make_sim()
        sensor = make_sensor((ObstructionEvent("truth-a", OBSTRUCTION, 0, 2),))
        one, two = [self.capture(sim, sensor, source) for source in ("V02", "V03")]
        for capture in (one, two):
            self.assertEqual(self.report(sim, capture).status, "accepted")
        claim = issue_claim(sim)
        result = sim.passive_evidence(claim.key)
        self.assertEqual(tuple(item.capture for item in result.usable), (one, two))
        self.assertEqual(sim.evidence_collection._queries, {})
        store = sim.evidence_collection.store
        self.assertEqual(store.get_by_id(0, "V02", one.key.episode, one.observation_id, sim.t).capture, one)
        self.assertEqual(store.by_source("V02", sim.t)[0].origin.sender_id, "V02")

    def test_explicit_active_after_passive_and_full_truth_isolation(self):
        sim = self.make_sim()
        sensor = make_sensor((ObstructionEvent("hidden-a", OBSTRUCTION, 0, 2),))
        first = self.capture(sim, sensor, "V02")
        later = self.capture(sim, sensor, "V03")
        self.capture(sim, sensor, "V01")
        self.report(sim, first)
        claim = issue_claim(sim)
        query = query_for(sim, claim, "V03")
        rngs = sim.rng.getstate(), sim.visual_rng.getstate(), sim.application_ingress.radio_rng.getstate()
        with patch.object(SyntheticEnvironment, "visible_extents", side_effect=AssertionError("Truth access")):
            available = sim.potential_witnesses(claim.key)
            self.assertEqual([w.source_id for w in available], ["V03"])
            self.assertFalse(hasattr(available[0].coverage, "reading"))
            self.assertEqual(sim.passive_evidence(claim.key).usable[0].capture, first)
            self.assertEqual(self.send_query(sim, claim, query).status, "delivered")
            self.assertEqual(self.send_query(sim, claim, query).status, "duplicate_query")
            self.assertEqual(sim.last_decisions[sim.vehicles["V03"].rsu]["packet"]["dst_port"], APPLICATION_PORT)
            reply = sim.build_witness_reply("V03", query.query_id)
            self.assertEqual(reply.observations, (later,))
            result = self.send_reply(sim, reply)
            self.assertEqual((result.status, result.observations), ("observations", ("accepted",)))
            self.assertEqual(self.send_reply(sim, reply).status, "duplicate_reply")
        self.assertEqual(len(sim.passive_evidence(claim.key).usable), 2)
        self.assertEqual(rngs, (sim.rng.getstate(), sim.visual_rng.getstate(), sim.application_ingress.radio_rng.getstate()))

    def test_explicit_clear_is_opposing_evidence_and_later_clear_is_outside_scope(self):
        sim = self.make_sim()
        sensor = make_sensor()
        for source in ("V02", "V03"):
            self.report(sim, self.capture(sim, sensor, source))
        claim = issue_claim(sim)
        self.assertEqual([r.capture.reading for r in sim.passive_evidence(claim.key).usable],
                         [Reading.CHECKED_CLEAR, Reading.CHECKED_CLEAR])
        sim = self.make_sim()
        sensor = make_sensor((ObstructionEvent("clears", OBSTRUCTION, 0, .1),))
        claim = issue_claim(sim)
        self.report(sim, self.capture(sim, sensor, "V02"))
        sim.step(.2)
        expired_event = self.capture(sim, sensor, "V02")
        self.assertEqual(expired_event.reading, Reading.CHECKED_CLEAR)
        self.report(sim, expired_event)
        self.assertEqual([r.capture.reading for r in sim.passive_evidence(claim.key).usable], [Reading.OBSTRUCTION])

    def test_unknown_from_missed_detection_occlusion_and_network_loss(self):
        sim = self.make_sim()
        sensor = make_sensor((ObstructionEvent("truth", OBSTRUCTION, 0, 2),), missed_detection_probability=1)
        missed = self.capture(sim, sensor, "V02")
        occluded = self.capture(sim, sensor, "V03", occluded=True)
        self.report(sim, occluded)
        claim = issue_claim(sim)
        self.assertEqual([w.source_id for w in sim.potential_witnesses(claim.key)], ["V02"])
        sim.config["loss_probability"] = 1
        self.assertEqual(self.report(sim, missed).status, "not_delivered")
        lost = query_for(sim, claim, "V02", query_id="lost", investigation="loss")
        self.assertEqual(self.send_query(sim, claim, lost).status, "not_delivered")
        self.assertIsNone(sim.build_witness_reply("V02", lost.query_id))
        sim.config["loss_probability"] = 0
        self.assertEqual(self.send_query(sim, claim, lost).status, "duplicate_query")
        query = query_for(sim, claim, "V02")
        self.assertEqual(self.send_query(sim, claim, query).status, "delivered")
        reply = sim.build_witness_reply("V02", query.query_id)
        result = self.send_reply(sim, reply)
        self.assertEqual((result.status, result.reason), ("unknown", "no_applicable_capture"))
        self.assertEqual(sim.passive_evidence(claim.key).usable, ())

    def test_relay_copies_preserve_origin_and_root_without_adding_votes(self):
        sim = self.make_sim()
        sensor = make_sensor((ObstructionEvent("truth", OBSTRUCTION, 0, 2),))
        capture = self.capture(sim, sensor, "V02")
        self.assertEqual(self.report(sim, capture, "V03", relay=True).status, "relay_rejected")
        self.assertEqual(self.report(sim, capture).status, "accepted")
        for sender in ("V03", "V04", "V03"):
            self.assertEqual(self.report(sim, capture, sender, relay=True).status, "duplicate")
        self.assertEqual(self.report(sim, capture, "V03").status, "capture_binding_mismatch")
        claim = issue_claim(sim)
        record, = sim.passive_evidence(claim.key).usable
        self.assertEqual(record.origin.sender_id, "V02")
        self.assertEqual([path.sender_id for path in record.relays], ["V03", "V04"])
        self.assertEqual(record.capture.key, capture.key)

    def test_spatial_and_event_ambiguity_and_hearsay(self):
        sim = self.make_sim()
        sensor = make_sensor((ObstructionEvent("one", OBSTRUCTION, 0, 2), ObstructionEvent("two", NEARBY, 0, 2)))
        for source, area in (("V02", replace(AREA, bounds=(12., 21., 20., 27.))),
                             ("V03", replace(AREA, bounds=(21., 22., 28., 32.)))):
            self.report(sim, self.capture(sim, sensor, source, area))
        wide = issue_claim(sim)
        self.assertEqual(len(sim.passive_evidence(wide.key).ambiguous), 2)
        self.assertEqual(sim.passive_evidence(wide.key).usable, ())
        narrow = issue_claim(sim, area=replace(AREA, bounds=(12., 21., 20., 27.)), claim_id="narrow")
        self.assertEqual([r.capture.key.source_id for r in sim.passive_evidence(narrow.key).usable], ["V02"])
        wrong_lane = issue_claim(sim, area=replace(AREA, lane_id="different"), claim_id="elsewhere")
        self.assertEqual(sim.passive_evidence(wrong_lane.key).usable, ())
        hearsay = sensor.sample(sim.sensor_pose("V04"), AREA, occluded=True)
        hearsay = replace(hearsay, reading=Reading.HEARSAY)
        self.assertEqual(sim.retain_sensor_capture(hearsay), "accepted")
        self.report(sim, hearsay)
        self.assertEqual(sim.passive_evidence(wide.key).unknown[0].capture.reading, Reading.HEARSAY)

    def test_delay_and_capture_repository_caps_and_expiry(self):
        sim = self.make_sim(CollectionSettings(observations=1, per_source=1, root_ids=2))
        sensor = make_sensor(maximum_delay=.25, lifetime=.5)
        capture = sensor.sample(sim.sensor_pose("V02"), AREA)
        self.assertGreater(capture.available_at, 0)
        self.assertEqual(sim.retain_sensor_capture(capture), "invalid_capture_context")
        for _ in range(3):
            sim.step(.1)
        self.assertEqual(sim.retain_sensor_capture(capture), "accepted")
        self.assertEqual(self.report(sim, capture).status, "accepted")
        other = self.capture(sim, make_sensor(), "V03")
        self.assertEqual(self.report(sim, other).status, "repository_capacity")
        for _ in range(3):
            sim.step(.1)
        self.assertIsNone(sim.evidence_collection.store.get(capture.key, sim.t))
        self.assertEqual(self.report(sim, other).status, "accepted")
        self.assertEqual(len(sim.evidence_collection.store._roots), 2)
        limited = self.make_sim(CollectionSettings(history=1, history_per_source=1, observation_bytes=1))
        sample = self.capture(limited, make_sensor(), "V02")
        self.assertEqual(self.report(limited, sample).status, "repository_capacity")
        self.assertEqual(limited.retain_sensor_capture(make_sensor().sample(limited.sensor_pose("V03"), AREA)),
                         "history_capacity")

    def test_historical_discovery_and_episode_turnover(self):
        sim = self.make_sim()
        self.capture(sim, make_sensor(), "V02")
        self.capture(sim, make_sensor(), "V01")
        claim = issue_claim(sim)
        sim.vehicles["V02"].x, sim.vehicles["V02"].y = 999, 999
        witness, = sim.potential_witnesses(claim.key)
        self.assertNotEqual(witness.coverage.coverage.position[:2], (999, 999))
        sim.vehicles["V02"].rsu = None
        self.assertEqual(sim.potential_witnesses(claim.key)[0].reachability, "unavailable")
        sim.vehicles["V02"].mobility_active = False
        sim._sync_application_presence()
        self.assertEqual(sim.potential_witnesses(claim.key)[0].reachability, "unavailable")
        sim.vehicles["V02"].mobility_active = True
        sim._sync_application_presence()
        self.assertEqual(sim.potential_witnesses(claim.key), ())

    def test_query_reply_validation_binding_capacity_and_timeout(self):
        sim = self.make_sim(CollectionSettings(outstanding=1))
        sensor = make_sensor()
        for source in ("V02", "V03"):
            self.capture(sim, sensor, source)
        claim = issue_claim(sim)
        query = query_for(sim, claim, "V02", delay=.15)
        self.assertEqual(decode_query(encode_wire(query)), query)
        self.assertEqual(sim.send_witness_query(sim.vehicles["V02"].rsu, claim.key, b"{}" * 400).status,
                         "invalid_payload")
        self.assertEqual(self.send_query(sim, claim, replace(query, run_id=99)).status, "invalid_query_context")
        self.assertEqual(self.send_query(sim, claim, query).status, "delivered")
        alternate = query_for(sim, claim, "V03", query_id="q2")
        self.assertEqual(self.send_query(sim, claim, alternate).status, "query_capacity")
        reply = sim.build_witness_reply("V02", query.query_id)
        self.assertEqual(decode_reply(encode_wire(reply)), reply)
        self.assertEqual(self.send_reply(sim, reply, source="V03").status, "reply_binding_mismatch")
        self.assertEqual(self.send_reply(sim, replace(reply, episode=900)).status, "reply_binding_mismatch")
        self.assertEqual(self.send_reply(sim, replace(reply, status="unknown", reason="invalid")).status, "invalid_payload")
        self.assertEqual(self.send_reply(sim, replace(reply, run_id=99)).status, "wrong_run")
        sim.step(.2)
        self.assertEqual(sim.evidence_collection.query_state(query.query_id), "expired")
        self.assertEqual(self.send_reply(sim, reply).status, "query_unavailable")
        self.assertEqual(sim.passive_evidence(claim.key).usable, ())

    def test_query_cancels_on_departure_and_pause_reset_clear_state(self):
        sim = self.make_sim()
        sensor = make_sensor()
        capture = self.capture(sim, sensor, "V02")
        claim = issue_claim(sim)
        query = query_for(sim, claim, "V02")
        self.send_query(sim, claim, query)
        reply = sim.build_witness_reply("V02", query.query_id)
        sim.set_running(False)
        self.assertIsNone(sim.build_witness_reply("V02", query.query_id))
        self.assertEqual(self.send_reply(sim, reply).status, "paused")
        sim.set_running(True)
        sim.vehicles["V02"].mobility_active = False
        sim._sync_application_presence()
        self.assertEqual(sim.evidence_collection.query_state(query.query_id), "unavailable")
        sim.vehicles["V02"].mobility_active = True
        sim._sync_application_presence()
        self.assertEqual(self.send_reply(sim, reply).status, "query_unavailable")
        sim.reset()
        self.assertIsNone(sim.passive_evidence(claim.key))
        self.assertEqual(self.report(sim, capture).status, "invalid_capture_context")
        self.assertIsNone(sim.evidence_collection.query_state(query.query_id))

    def test_existing_m1_m3_and_rsu_capacity_apply_to_carrier(self):
        sim = self.make_sim()
        capture = self.capture(sim, make_sensor(), "V02")
        claim = issue_claim(sim)
        query = query_for(sim, claim, "V02")
        rsu = sim.vehicles["V02"].rsu
        rule = sim.upsert_rule({"source": rsu, "destination": "V02", "dst_port": APPLICATION_PORT,
                                "protocol": "UDP", "action": "DROP"})
        self.assertEqual(self.send_query(sim, claim, query).status, "not_delivered")
        self.assertEqual(sim.last_decisions[rsu]["outcome"], "M1_STATIC_DROP")
        self.assertIsNone(sim.build_witness_reply("V02", query.query_id))
        source = sim.vehicles["V02"]
        source.reputation = .10
        rate, _ = sim._m3_policy(source)
        source.meter_buckets["m3", "m3"] = {"rate": rate, "at": sim.t, "tokens": 0}
        self.assertEqual(self.report(sim, capture).status, "not_delivered")
        self.assertEqual(sim.last_decisions[source.id]["outcome"], "RATE_LIMIT")
        source.reputation = 1
        sim.rsu_tokens[rsu] = 0
        self.assertEqual(self.report(sim, capture).status, "not_delivered")
        self.assertEqual(sim.last_decisions[source.id]["outcome"], "RSU_CONGESTION")
        self.assertEqual(sim.passive_evidence(claim.key).usable, ())

    def test_disabled_by_default_and_no_unsolicited_traffic(self):
        plain = SimEngine()
        self.assertEqual(plain.send_observation("V01", "RSU-1", b"{}").status, "disabled")
        self.assertIsNone(plain.sensor_pose("V01"))
        without = SimEngine(application_settings=ApplicationSettings())
        with_collection = SimEngine(application_settings=ApplicationSettings(), collection_settings=CollectionSettings())
        for sim in (without, with_collection):
            sim.set_scenario("combined")
            for _ in range(60):
                sim.step(.1)
        self.assertEqual(without.status(), with_collection.status())
        self.assertEqual(without.rng.getstate(), with_collection.rng.getstate())
