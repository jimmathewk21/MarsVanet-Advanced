"""Narrow runtime adapter for the Stage 4E manager, used with the engine lock held."""
from backend.security.m4.assessment import BehavioralTrust
from backend.security.m4.transport import encode_wire


class LiveRuntime:
    def __init__(self, engine):
        self._engine = engine
        self.now = engine.t
        self.tick = engine.tick_index

    @property
    def revision(self):
        return self._engine.evidence_collection.store.revision

    def episode(self, source):
        return self._engine.application_episode(source)

    def claim(self, key):
        return self._engine.application_claim(key)

    def claims(self, source, episode):
        return self._engine.application_claims_for_source(source, episode)

    def authorized(self, key, candidate):
        handoff = self._engine.application_critical_handoff(key)
        return (handoff is not None and handoff.authority == candidate.priority_basis
                and handoff.observation.scope == candidate.claim_scope
                and handoff.observation.observed_at == candidate.observed_at
                and candidate.expires_at <= handoff.observation.expires_at)

    def scheduler_pending(self):
        return bool(self._engine.verification_scheduler.pending_vehicle_ids())

    def pull(self, limit):
        return self._engine.verification_scheduler.dispatch(self.now, self._engine._verification_results(), limit=limit)

    def evidence(self, key):
        return self._engine.passive_evidence(key)

    def observation(self, root):
        return self._engine.evidence_collection.store.get(root, self.now)

    def witnesses(self, key):
        return self._engine.potential_witnesses(key)

    def query_state(self, query_id):
        return self._engine.evidence_collection.query_state(query_id)

    def close_query(self, query_id):
        self._engine.evidence_collection.close_query(query_id)

    def has_query_capacity(self):
        return self._engine.evidence_collection.has_query_capacity()

    def send_query(self, rsu, key, wire):
        return self._engine.send_witness_query(rsu, key, wire)

    def offer_reply(self, witness, query_id):
        vehicle = self._engine.vehicles.get(witness)
        if vehicle is None or vehicle.rsu is None:
            return
        reply = self._engine.build_witness_reply(witness, query_id)
        if reply is not None:
            self._engine.send_witness_reply(witness, vehicle.rsu, encode_wire(reply))

    def trust(self, matches):
        if not self._engine.config["m3_enabled"]:
            return ()
        keys = dict.fromkeys((observation.capture.key.source_id, observation.capture.key.episode)
                             for observation in matches.usable)
        mode = self._engine.config.get("trust_mode", "legacy")
        snapshots = []
        for source, episode in keys:
            if self.episode(source) != episode:
                continue
            vehicle = self._engine.vehicles[source]
            adaptive = vehicle.adaptive_trust
            if mode == "legacy":
                snapshots.append(BehavioralTrust(self._engine.traffic_generation, source, episode, mode,
                                                 vehicle.reputation, None, self.now, "m3:legacy-engine-view"))
            elif (adaptive is not None and adaptive.latest is not None
                  and adaptive.latest["time"] >= self._engine.application_ingress.presence(source)[1] - 1e-8):
                snapshots.append(BehavioralTrust(self._engine.traffic_generation, source, episode, mode,
                                                 adaptive.score, adaptive.confidence, adaptive.latest["time"],
                                                 "m3:adaptive-decision"))
        return tuple(snapshots)
