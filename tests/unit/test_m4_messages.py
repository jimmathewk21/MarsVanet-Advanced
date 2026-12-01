from dataclasses import asdict, FrozenInstanceError
import json
import unittest

from backend.core.engine import SimEngine
from backend.security.doubt.models import DoubtSettings
from backend.security.m4.claims import CLAIM_SCHEMA, COLLISION, ClaimKey
from backend.security.m4.ingress import ApplicationSettings, IssuerPolicy
from backend.security.m4.messages import APPLICATION_PORT, MESSAGE_SCHEMA, SemanticClass, parse_message
from backend.security.m4.registry import RegistryLimits
from backend.security.verification.models import VerificationSettings


def wire(value):
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


def message(sim, source="V01", claim_id="c1", *, semantic="factual_claim", expires=None):
    now = sim.t
    content = dict(schema=CLAIM_SCHEMA, claim_id=claim_id, event_type=COLLISION, predicate=COLLISION,
                   scope=dict(coordinate_frame="marsnet_map_m", road_id="road-a", lane_id="lane-1",
                              bounds=[10, 20, 30, 40]),
                   observed_at=now, valid_from=now, expires_at=now + 8 if expires is None else expires,
                   values={"blocked": True}, requested_urgency=semantic == "emergency_claim")
    if semantic == "accusation":
        content["values"]["subject_id"] = "V02"
    elif semantic == "casual":
        content = {"text": "Hello"}
    elif semantic == "routine_telemetry":
        content = {"sampled_at": now, "speed_mps": 14}
    return dict(schema=MESSAGE_SCHEMA, message_id=f"msg-{claim_id}", semantic_class=semantic,
                transport_class="application_data", run_id=sim.traffic_generation, source_id=source,
                episode=sim.application_episode(source), created_at=now, payload=content)


class ApplicationIngressTests(unittest.TestCase):
    def make_sim(self, limits=None, policies=()):
        settings = ApplicationSettings(limits or RegistryLimits(), policies)
        sim = SimEngine(application_settings=settings, doubt_settings=DoubtSettings(),
                        verification_settings=VerificationSettings(claim_authorities=("rsu-policy",)))
        sim.set_config({"loss_probability": 0})
        return sim

    def offer(self, sim, value, *, sender=None, relayed=False):
        sender = sender or value["source_id"]
        return sim.send_application_message(sender, sim.vehicles[sender].rsu, wire(value), relayed=relayed)

    def test_valid_classes_and_immutable_typed_predicate(self):
        sim = self.make_sim()
        for index, semantic in enumerate(SemanticClass):
            with self.subTest(semantic=semantic):
                received = self.offer(sim, message(sim, claim_id=f"c{index}", semantic=semantic.value))
                self.assertEqual(received.status, "accepted")
                self.assertIs(received.delivery.message.semantic_class, semantic)
                self.assertEqual(received.delivery.origin_ingress.sender_id, "V01")
                if received.claim:
                    self.assertEqual(received.claim.content.predicate, COLLISION)
                    self.assertEqual(received.claim.content.scope.bounds, (10.0, 20.0, 30.0, 40.0))
                    self.assertIs(sim.application_claim(received.claim.key), received.claim)
                    with self.assertRaises(FrozenInstanceError):
                        received.claim.content.values.blocked = False

    def test_malformed_nonfinite_unsupported_and_untrusted_fields(self):
        sim = self.make_sim()
        for invalid in (b"{", b"\xff", b"{}" * 1500, b'{"x":1,"x":2}', b"[" * 1200):
            with self.subTest(invalid=invalid[:8]), self.assertRaises(ValueError):
                parse_message(invalid)
        for field, entry in (("schema", "marsnet.message.v2"), ("created_at", float("nan")),
                             ("episode", True), ("transport_class", "SAFETY"), ("scenario", "normal"),
                             ("ingress_rsu", "RSU-1")):
            value = message(sim)
            value[field] = entry
            with self.subTest(field=field), self.assertRaises(ValueError):
                parse_message(wire(value))
        for field, entry in (("schema", "marsnet.claim.v2"), ("predicate", "other_event"),
                             ("observed_at", float("inf")), ("expires_at", 0), ("valid_from", 1),
                             ("expires_at", 31), ("time_uncertainty", -1), ("criticality", {}),
                             ("event_id", "ground-truth-only"), ("attacker", "V01")):
            value = message(sim)
            value["payload"][field] = entry
            with self.subTest(field=field), self.assertRaises(ValueError):
                parse_message(wire(value))

    def test_time_run_origin_and_presence_binding(self):
        sim = self.make_sim()
        value = message(sim)
        self.assertEqual(self.offer(sim, value, sender="V02").status, "identity_mismatch")
        self.assertEqual(self.offer(sim, dict(value, episode=999)).status, "episode_mismatch")
        self.assertEqual(self.offer(sim, dict(value, run_id=9)).status, "wrong_run")
        self.assertEqual(self.offer(sim, dict(value, created_at=1)).status, "invalid_message_time")
        expired = message(sim, expires=.05)
        sim.step(.1)
        self.assertEqual(self.offer(sim, expired).status, "invalid_claim_time")
        self.assertEqual(sim.application_claims_for_source("V01", value["episode"]), ())

    def test_idempotence_conflict_and_verified_relay_lineage(self):
        sim = self.make_sim()
        value = message(sim)
        self.assertEqual(self.offer(sim, value, sender="V02", relayed=True).status, "relay_rejected")
        original = self.offer(sim, value)
        duplicate = self.offer(sim, dict(value, message_id="another-copy"))
        relay = self.offer(sim, value, sender="V02", relayed=True)
        self.assertIs(duplicate.claim, original.claim)
        self.assertEqual(relay.status, "duplicate")
        self.assertIs(relay.claim, original.claim)
        self.assertEqual(relay.delivery.origin_ingress, original.delivery.origin_ingress)
        self.assertEqual(relay.delivery.relay_ingress.sender_id, "V02")
        value["payload"]["values"]["blocked"] = False
        self.assertEqual(self.offer(sim, value, sender="V02", relayed=True).status, "relay_rejected")
        self.assertEqual(self.offer(sim, value).status, "claim_id_conflict")
        self.assertEqual(len(sim.application_claims_for_source("V01", original.claim.key.episode)), 1)

    def test_correction_replaces_only_its_predecessor_and_keeps_identity_ledger(self):
        sim = self.make_sim(RegistryLimits(claims=1, per_source=1))
        original_value = message(sim, expires=.05)
        original = self.offer(sim, original_value).claim
        correction = message(sim, claim_id="fix")
        correction["payload"]["supersedes"] = "unseen"
        self.assertEqual(self.offer(sim, correction).status, "invalid_supersession")
        correction["payload"].update(supersedes="c1", values={"blocked": False})
        self.assertEqual(self.offer(sim, correction).status, "accepted")
        self.assertIsNone(sim.application_claim(original.key))
        branch = message(sim, claim_id="branch")
        branch["payload"]["supersedes"] = "c1"
        self.assertEqual(self.offer(sim, branch).status, "invalid_supersession")
        sim.step(.1)
        changed = message(sim)
        self.assertEqual(self.offer(sim, changed).status, "claim_id_conflict")

    def test_capacity_limits_reject_new_claims_without_evicting_live_claims(self):
        sim = self.make_sim(RegistryLimits(claims=2, per_source=1, identities=2, identities_per_source=1))
        original = self.offer(sim, message(sim, expires=.05)).claim
        self.assertEqual(self.offer(sim, message(sim, claim_id="second")).status, "identity_capacity")
        self.assertEqual(self.offer(sim, message(sim, source="V02")).status, "accepted")
        self.assertEqual(self.offer(sim, message(sim, source="V03")).status, "identity_capacity")
        self.assertIs(sim.application_claim(original.key), original)
        sim.step(.1)
        self.assertIsNone(sim.application_claim(original.key))
        self.assertEqual(self.offer(sim, message(sim, claim_id="new")).status, "identity_capacity")
        small = self.make_sim(RegistryLimits(payload_bytes=1))
        self.assertEqual(self.offer(small, message(small)).status, "registry_capacity")
        limited = self.make_sim(RegistryLimits(claims=1, per_source=1, offers_per_tick=2))
        original_value = message(limited)
        self.assertEqual(self.offer(limited, original_value).status, "accepted")
        self.assertEqual(self.offer(limited, message(limited, source="V02")).status, "registry_capacity")
        self.assertEqual(self.offer(limited, original_value).status, "tick_capacity")
        limited.step(.1)
        self.assertEqual(self.offer(limited, original_value).status, "duplicate")

    def test_authorization_is_explicit_scoped_bounded_and_scheduler_compatible(self):
        rsu = SimEngine().vehicles["V01"].rsu
        policy = IssuerPolicy("rsu-policy", "rev-1", ("V01",), rsu, "road-a")
        sim = self.make_sim(policies=(policy,))
        emergency = self.offer(sim, message(sim, semantic="emergency_claim")).claim
        self.assertIsNone(emergency.criticality)
        self.assertIsNone(sim.application_critical_handoff(emergency.key))
        self.assertIsNone(sim.grant_application_criticality(emergency.key, issuer="V01", expires_at=1))
        self.assertIsNone(sim.grant_application_criticality(emergency.key, issuer="rsu-policy", expires_at=9))
        scoped = message(sim, claim_id="wrong", semantic="emergency_claim")
        scoped["payload"]["scope"]["road_id"] = "wrong-road"
        wrong = self.offer(sim, scoped).claim
        self.assertIsNone(sim.grant_application_criticality(wrong.key, issuer="rsu-policy", expires_at=1))
        grant = sim.grant_application_criticality(emergency.key, issuer="rsu-policy", expires_at=.15).criticality
        self.assertEqual(grant.claim_key, emergency.key)
        self.assertEqual(grant.policy_revision, "rev-1")
        self.assertEqual(grant.approved_scope, emergency.content.scope)
        another = self.offer(sim, message(sim, claim_id="second", semantic="emergency_claim")).claim
        self.assertIsNone(sim.grant_application_criticality(another.key, issuer="rsu-policy", expires_at=1))
        self.assertEqual(sim.verification_snapshot().pending, ())
        candidate = sim.application_critical_handoff(emergency.key)
        sim.vehicles["V01"].rsu = "RSU-3"
        self.assertIsNone(sim.application_critical_handoff(emergency.key))
        sim.vehicles["V01"].rsu = rsu
        isolated = SimEngine(doubt_settings=DoubtSettings(),
                             verification_settings=VerificationSettings(claim_authorities=("rsu-policy",)))
        decision = isolated.submit_verification_claim(candidate.observation, authority=candidate.authority)
        self.assertEqual(decision.outcome, "admitted")
        sim.step(.2)
        self.assertIsNone(sim.application_critical_handoff(emergency.key))

    def test_accusation_does_not_punish_or_expose_ground_truth(self):
        sim = self.make_sim()
        sim.set_scenario("combined")
        before = [(node.reputation, node.m2_stage) for node in sim.vehicles.values()]
        result = self.offer(sim, message(sim, semantic="accusation"))
        self.assertEqual(result.claim.content.values.subject_id, "V02")
        payload = json.dumps(asdict(result.claim))
        for field in ('"attacker"', '"scenario"', '"ground_truth"', '"event_id"'):
            self.assertNotIn(field, payload)
        self.assertEqual(before, [(node.reputation, node.m2_stage) for node in sim.vehicles.values()])
        self.assertEqual(sim.verification_snapshot().pending, ())

    def test_modeled_drop_prevents_application_parsing_and_keeps_existing_rngs(self):
        sim = self.make_sim()
        sim.upsert_rule({"source": "V01", "protocol": "UDP", "dst_port": APPLICATION_PORT, "action": "DROP"})
        original_rngs = sim.rng.getstate(), sim.visual_rng.getstate(), sim.verification_scheduler._rng.getstate()
        self.assertEqual(sim.send_application_message("V01", sim.vehicles["V01"].rsu, b"invalid").status,
                         "not_delivered")
        self.assertEqual(sim.last_decisions["V01"]["outcome"], "M1_STATIC_DROP")
        self.assertEqual(original_rngs, (sim.rng.getstate(), sim.visual_rng.getstate(),
                                         sim.verification_scheduler._rng.getstate()))
        self.assertEqual(sim.application_claims_for_source("V01", sim.application_episode("V01")), ())

    def test_invalid_route_loss_congestion_and_oversize_leave_registry_empty(self):
        sim = self.make_sim()
        source = sim.vehicles["V01"]
        wrong_rsu = next(rsu for rsu in sim.rsu_tokens if rsu != source.rsu)
        value = wire(message(sim))
        self.assertEqual(sim.send_application_message(source.id, wrong_rsu, value).status, "not_delivered")
        self.assertEqual(sim.last_decisions[source.id]["outcome"], "NO_ROUTE")
        sim.config["loss_probability"] = 1
        self.assertEqual(sim.send_application_message(source.id, source.rsu, value).status, "not_delivered")
        self.assertEqual(sim.last_decisions[source.id]["outcome"], "RADIO_LOSS")
        sim.config["loss_probability"] = 0
        sim.rsu_tokens[source.rsu] = 0
        self.assertEqual(sim.send_application_message(source.id, source.rsu, value).status, "not_delivered")
        self.assertEqual(sim.last_decisions[source.id]["outcome"], "RSU_CONGESTION")
        self.assertEqual(sim.send_application_message(source.id, source.rsu, b"x" * 2049).status, "invalid_payload")
        self.assertEqual(sim.application_claims_for_source(source.id, sim.application_episode(source.id)), ())

    def test_application_carrier_obeys_the_existing_non_safety_m3_meter(self):
        sim = self.make_sim()
        source = sim.vehicles["V01"]
        source.reputation = .10
        rate, _ = sim._m3_policy(source)
        source.meter_buckets["m3", "m3"] = {"rate": rate, "at": sim.t, "tokens": 0}
        self.assertEqual(self.offer(sim, message(sim, semantic="emergency_claim")).status, "not_delivered")
        self.assertEqual(sim.last_decisions[source.id]["outcome"], "RATE_LIMIT")
        self.assertEqual(sim.totals["m3_meter_drops"], 1)

    def test_lifecycle_handover_departure_reappearance_pause_and_reset(self):
        sim = self.make_sim()
        first = message(sim)
        key = self.offer(sim, first).claim.key
        sim.vehicles["V01"].rsu = "RSU-3"
        self.assertIsNotNone(sim.application_claim(key))
        sim.vehicles["V01"].mobility_active = False
        sim._sync_application_presence()
        self.assertIsNone(sim.application_claim(key))
        sim.vehicles["V01"].mobility_active = True
        sim._sync_application_presence()
        self.assertNotEqual(sim.application_episode("V01"), key.episode)
        self.assertEqual(self.offer(sim, first).status, "episode_mismatch")
        accepted = self.offer(sim, message(sim)).claim
        sim.set_running(False)
        self.assertEqual(self.offer(sim, message(sim)).status, "paused")
        self.assertIs(sim.application_claim(accepted.key), accepted)
        sim.reset()
        self.assertEqual(self.offer(sim, first).status, "wrong_run")
        self.assertIsNone(sim.application_claim(accepted.key))
        self.assertEqual(self.offer(sim, message(sim)).status, "accepted")

    def test_disabled_default_does_not_change_state_or_send_packets(self):
        sim = SimEngine()
        before = (sim.status(), sim.simulation_report(), sim.rng.getstate(), sim.visual_rng.getstate())
        self.assertEqual(sim.send_application_message("V01", "RSU-1", b"{}").status, "disabled")
        self.assertIsNone(sim.application_claim(ClaimKey(0, "V01", 1, "c1")))
        self.assertEqual(before, (sim.status(), sim.simulation_report(), sim.rng.getstate(), sim.visual_rng.getstate()))
