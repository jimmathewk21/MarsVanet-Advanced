from dataclasses import replace
import unittest

from backend.core.engine import SimEngine
from backend.core.rsu_intelligence import open_rsu_publisher
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.windows import WindowLengths
from backend.security.enforcement import ObservationRef
from backend.security.intelligence import (
    IntelligenceKey, IntelligencePublisher, RSUIntelligenceCache, Summary, encode_update,
)
from backend.security.stage5.evidence import Settings
from tests.unit.test_m4_live_verification import capture_from, deliver_claim, grant, make_live, obstruction_sensor


class PublicationTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.reader = object()
        self.key = IntelligenceKey("V01", "serving")
        self.research = IntelligenceKey("V01", "candidate")
        self.visible = True
        self.score = .75
        self.source = IntelligencePublisher(
            "controller", "RSU-1", 2, self.reader, (self.key, self.research), 10.,
            lambda: self.now, lambda key: self.visible, self.capture,
        )
        self.cache = RSUIntelligenceCache(self.source, self.reader)

    def capture(self, key, now):
        if key == self.research:
            return Summary(ObservationRef("stage5-candidate", 2, 1, 0.), 2., (.99, .8, "UPDATED"))
        return Summary(ObservationRef("sim-policy", 2, int(now * 10), now), now + 2,
                       ("legacy", self.score, None, "NORMAL", None, None))

    def read(self):
        return self.cache.read(self.reader, self.key, classification="serving")

    def sync(self):
        self.assertEqual(self.cache.admit(self.source, self.source.snapshot(self.reader)), "APPLIED")

    def test_initial_state_and_bounded_renewal(self):
        first = self.source.refresh(self.key)
        self.assertEqual(self.cache.admit(self.source, first), "GAP")
        self.assertIsNone(self.read())
        self.sync()
        self.assertEqual(self.cache.admit(self.source, first), "DUPLICATE")
        self.assertEqual(self.read().values[1], .75)
        self.assertLess(len(encode_update(first)), 768)
        self.now = .5
        self.assertIsNone(self.source.refresh(self.key))
        self.now = 1.
        update = self.source.refresh(self.key)
        self.assertEqual(self.cache.admit(self.source, update), "APPLIED")
        self.assertEqual(self.cache.admit(self.source, replace(update, version=update.version + 1,
                                                              records=first.records)), "STALE_EVIDENCE")
        self.assertEqual(self.cache.admit(self.source, first), "STALE")
        self.assertEqual(self.cache.admit(self.source, update), "DUPLICATE")
        self.now = 3.
        self.assertIsNone(self.read())
        self.assertEqual(self.cache.admit(self.source, update), "DUPLICATE")

    def test_gap_conflict_and_snapshot_recovery(self):
        self.sync()
        initial = self.source.refresh(self.key)
        self.score = .8
        later = self.source.refresh(self.key)
        self.assertEqual(self.cache.admit(self.source, later), "GAP")
        self.assertEqual(self.cache.admit(self.source, initial), "STALE")
        self.assertTrue(self.cache.needs_snapshot)
        self.sync()
        self.assertEqual(self.read().values[1], .8)
        self.assertEqual(self.cache.admit(self.source, replace(later, records=initial.records)), "CONFLICT")
        self.assertIsNone(self.read())
        self.sync()
        self.assertEqual(self.read().values[1], .8)

    def test_security_and_research_separation(self):
        self.sync()
        research = self.source.refresh(self.research)
        self.assertIsNone(self.source.snapshot(object()))
        self.assertEqual(self.cache.admit(object(), research), "UNAUTHORIZED")
        self.assertEqual(RSUIntelligenceCache(self.source, object()).admit(self.source, research),
                         "UNAUTHORIZED")
        for changed in (replace(research, rsu="RSU-2"), replace(research, schema="v0"),
                        replace(research, generation=1), replace(research, stream_id="superseded"),
                        replace(research, records=((self.key, None), ())),
                        replace(research, records=((self.key, research.records[0][1]),))):
            self.assertEqual(self.cache.admit(self.source, changed), "INVALID")
        self.assertEqual(self.cache.admit(self.source, research), "APPLIED")
        self.assertIsNone(self.cache.read(self.reader, self.research, classification="serving"))
        self.assertIsNone(self.cache.read(object(), self.research, classification="research"))
        self.assertEqual(self.cache.read(self.reader, self.research, classification="research").values[0], .99)
        self.now = 1.
        self.assertIsNone(self.source.refresh(self.research))
        self.now = 2.
        self.assertIsNone(self.cache.read(self.reader, self.research, classification="research"))
        self.assertIsNotNone(self.source.refresh(self.research))  # tombstone
        self.source.close()
        self.assertIsNone(self.source.snapshot(self.reader))

    def test_withdrawal_eviction_capacity_and_delayed_expiry(self):
        self.sync()
        initial = self.source.refresh(self.key)
        self.visible = False
        self.assertIsNone(self.read())
        withdrawal = self.source.refresh(self.key)
        self.assertEqual(withdrawal.records, ((self.key, None),))
        self.assertEqual(self.cache.admit(self.source, initial), "UNAUTHORIZED")
        self.assertEqual(self.cache.admit(self.source, withdrawal), "GAP")
        self.sync()
        self.visible = True
        refreshed = self.source.refresh(self.key)
        self.now = 2.
        self.assertEqual(self.cache.admit(self.source, refreshed), "EXPIRED")
        self.assertIsNone(self.read())
        with self.assertRaises(ValueError):
            IntelligencePublisher("controller", "RSU-1", 2, self.reader,
                                  tuple(IntelligenceKey(f"V{i}", "serving") for i in range(129)), 10.,
                                  lambda: self.now, lambda key: True, self.capture)
        with self.assertRaises(ValueError):
            IntelligencePublisher("controller", "RSU-1", 2, self.reader,
                                  tuple(IntelligenceKey(f"R{i}", "regional") for i in range(33)), 10.,
                                  lambda: self.now, lambda key: True, self.capture)


class SimulatorPublicationTest(unittest.TestCase):
    def test_candidate_and_optional_traffic_use_existing_scoped_results(self):
        engine = SimEngine(stage5_settings=Settings(), traffic_windows=WindowLengths(),
                           baseline_settings=BaselineSettings(), evidence_settings=EvidenceSettings())
        for _ in range(50):
            engine.step(.1)
        subject = next(source for source in engine.vehicles if engine.latest_traffic_evidence(source))
        rsu, reader = engine.vehicles[subject].rsu, object()
        candidate = engine.stage5_component_result(rsu, subject)
        evidence = engine.latest_traffic_evidence(subject)
        keys = tuple(IntelligenceKey(subject, kind) for kind in ("traffic", "candidate"))
        publisher = open_rsu_publisher(engine, rsu, reader, keys, expires_at=15.)
        cache = RSUIntelligenceCache(publisher, reader)
        for key in keys:
            publisher.refresh(key)
        self.assertEqual(cache.admit(publisher, publisher.snapshot(reader)), "APPLIED")
        traffic = cache.read(reader, keys[0], classification="research")
        research = cache.read(reader, keys[1], classification="research")
        self.assertEqual(traffic.evidence.observed_at, evidence.time)
        self.assertEqual(traffic.values, (evidence.m2_state, evidence.quality.coverage,
                                          evidence.quality.observation, evidence.quality.valid))
        self.assertEqual(research.values, (candidate.score, candidate.confidence, candidate.outcome))
        self.assertIsNone(cache.read(reader, keys[1], classification="serving"))

    def test_only_m4_disposition_leaves_the_authority(self):
        engine = make_live()
        sensor = obstruction_sensor()
        for source in ("V02", "V03"):
            capture_from(engine, sensor, source)
        claim = deliver_claim(engine, claim_id="private-test-claim")
        self.assertIsNotNone(grant(engine, claim))
        engine.step(.1)
        key, reader = IntelligenceKey("V01", "m4"), object()
        publisher = open_rsu_publisher(engine, engine.vehicles["V01"].rsu, reader, (key,), expires_at=10.)
        cache = RSUIntelligenceCache(publisher, reader)
        update = publisher.refresh(key)
        self.assertIsNotNone(update)
        self.assertNotIn(b"roots", encode_update(update))
        self.assertNotIn(claim.key.claim_id.encode(), encode_update(update))
        self.assertEqual(cache.admit(publisher, publisher.snapshot(reader)), "APPLIED")
        self.assertEqual(cache.read(reader, key, classification="advisory").values, ("CORROBORATED",))
        self.assertIsNone(cache.read(reader, key, classification="serving"))

    def test_serving_scope_and_native_independence(self):
        engine = SimEngine()
        vehicle = next(v for v in engine.vehicles.values() if v.rsu)
        rsu, consumer = vehicle.rsu, object()
        key = IntelligenceKey(vehicle.id, "serving")
        publisher = open_rsu_publisher(engine, rsu, consumer, (key,), expires_at=20.)
        cache = RSUIntelligenceCache(publisher, consumer)
        vehicle.m2_stage, vehicle.meter_expires = "METER", 1.
        publisher.refresh(key)
        self.assertEqual(cache.admit(publisher, publisher.snapshot(consumer)), "APPLIED")
        self.assertEqual(cache.read(consumer, key, classification="serving").values,
                         ("legacy", vehicle.reputation, None, "METER", 1., None))
        engine.t = 1.
        self.assertIsNone(cache.read(consumer, key, classification="serving"))
        original_position = vehicle.x
        vehicle.x = -10000
        engine._associate()
        vehicle.x = original_position
        engine._associate()
        self.assertEqual(vehicle.rsu, rsu)
        self.assertIsNone(cache.read(consumer, key, classification="serving"))
        self.assertEqual(publisher.refresh(key).records, ((key, None),))
        engine.reset()
        self.assertIsNone(cache.read(consumer, key, classification="serving"))

    def test_existing_regional_result_is_optional_and_research_only(self):
        engine = SimEngine(stage5_settings=Settings())
        region = "east"
        engine.stage5.regions.cell(region, engine.t)
        region_key = IntelligenceKey(region, "regional")
        reader = object()
        rsu = engine.rsus[0]["id"]
        publisher = open_rsu_publisher(engine, rsu, reader, (region_key,), expires_at=15.)
        cache = RSUIntelligenceCache(publisher, reader)
        self.assertIsNone(publisher.refresh(region_key))
        engine.stage5.regions.publish(engine.t)
        publisher.refresh(region_key)
        self.assertEqual(cache.admit(publisher, publisher.snapshot(reader)), "APPLIED")
        self.assertEqual(cache.read(reader, region_key, classification="research").values,
                         (None, None, "EXPOSURE_UNAVAILABLE"))
        self.assertIsNone(cache.read(reader, region_key, classification="serving"))

    def test_publication_failure_preserves_matched_enforcement(self):
        control, engine = SimEngine(seed=14), SimEngine(seed=14)
        for sim in (control, engine):
            sim.set_scenario("combined")
        vehicle = next(v for v in engine.vehicles.values() if v.rsu)
        reader, key = object(), IntelligenceKey(vehicle.id, "serving")
        publisher = open_rsu_publisher(engine, vehicle.rsu, reader, (key,), expires_at=15.)
        cache = RSUIntelligenceCache(publisher, reader)
        for _ in range(60):
            control.step(.1)
            engine.step(.1)
            update = publisher.refresh(key)
            if update is not None:
                self.assertEqual(cache.admit(object(), update), "UNAUTHORIZED")
        self.assertEqual(engine.status(), control.status())
        self.assertEqual(engine.simulation_report(), control.simulation_report())
