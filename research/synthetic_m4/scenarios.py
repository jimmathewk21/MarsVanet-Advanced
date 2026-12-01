"""Explicit reproducible research demonstrations. The runtime never reads fixture truth."""
from dataclasses import asdict, replace
import json

from backend.security.m4.claims import CLAIM_SCHEMA, COLLISION, LaneScope
from backend.security.m4.ingress import IssuerPolicy
from backend.security.m4.messages import MESSAGE_SCHEMA
from backend.security.m4.transport import encode_wire

from .environment import ObstructionEvent, SyntheticEnvironment
from .sensing import SensorSettings, SyntheticSensor

SCENARIOS = {
    "passive": "Lane obstruction · passive evidence",
    "active": "Lane obstruction · active collection",
    "checked_clear": "Checked-clear evidence",
    "low_doubt": "Low-doubt randomized audit",
    "shared_lineage": "Shared witness lineage",
    "independent_false": "Apparently independent false reports",
    "visibility": "Limited visibility and unavailable witnesses",
    "conflict": "Conflicting observations",
    "clearance": "Event clearance and expiry",
    "capacity": "Constrained capacity and session saturation",
}

SENSOR = SensorSettings(range_m=1000, field_of_view=360, maximum_delay=0,
                        uncertainty_m=0, false_detection_probability=0, missed_detection_probability=0)


def begin_scenario(sim, name, *, truth_id="offline-obstruction"):
    """Start a fresh explicit fixture. Saved settings remain available for the next normal run."""
    if type(name) is not str or name not in SCENARIOS:
        raise ValueError("Unknown M4 scenario")
    base_stage3 = sim.next_verification_settings or sim.verification_settings()
    base_m4 = sim.next_m4_settings or sim.m4_settings()
    if not all((*base_stage3, *base_m4)):
        raise ValueError("Save the Stage 3 observer and scheduler and all M4 capabilities before starting a scenario")
    if name == "low_doubt" and not all(sim.next_traffic_settings or sim.traffic_settings()):
        raise ValueError("The audit scenario requires Stage 2 collection, preprocessing and structured evidence")
    if name == "capacity" and sim.config["rsu_backhaul_mbps"] != .25:
        raise ValueError("Set RSU backhaul to 0.25 Mbps in Controller configuration before starting this fixture")
    ids = tuple(sim.vehicles)
    policies = tuple(IssuerPolicy(f"m4-demo-{rsu['id']}", "scenario-v1", ids, rsu["id"], "fixture-road")
                     for rsu in sim.rsus)
    observer, scheduler = base_stage3
    authorities = tuple(dict.fromkeys((*scheduler.claim_authorities, *(p.issuer for p in policies))))
    scheduler = replace(scheduler, claim_authorities=authorities)
    if name == "low_doubt":
        observer = replace(observer, m2_reference_scopes=("local", "regional", "global"))
        scheduler = replace(scheduler, audit_seed=31, audit_probability=1., audit_interval=5.)
    app, collection, live = base_m4
    app = replace(app, issuer_policies=policies)
    if name == "capacity":
        live = replace(live, version="marsnet.m4.capacity-fixture.v1", sessions=1, queries_per_window=1,
                       accepted_reply_bytes_per_window=1)
    sim.next_verification_settings = base_stage3
    sim.next_m4_settings = base_m4
    sim.reset()
    sim.configure_verification_for_new_run(observer, scheduler)
    sim.configure_m4_for_new_run(app, collection, live)
    return ScenarioRun(name, sim.traffic_generation, truth_id)


class ScenarioRun:
    def __init__(self, name, generation, truth_id):
        self.name = name
        self.generation = generation
        self.truth_id = truth_id
        self.started = None
        self.finished = False
        self.claim_keys = []
        self.scope = None

    @staticmethod
    def _scope(sim, source):
        x, y, _ = sim.sensor_pose(source).position
        x, y = round(x), round(y)
        return LaneScope("marsnet_map_m", "fixture-road", "fixture-lane", (x-15, y-15, x+15, y+15))

    def _sensor(self, sim, events=(), **kwargs):
        return SyntheticSensor(SyntheticEnvironment(events), seed=sim.seed, settings=replace(SENSOR, **kwargs))

    def _capture(self, sim, source, sensor, *, publish=True, occluded=False):
        capture = sensor.sample(sim.sensor_pose(source), self.scope, occluded=occluded)
        if sim.retain_sensor_capture(capture) != "accepted":
            return None
        if publish:
            reply = sim.send_observation(source, sim.vehicles[source].rsu, encode_wire(capture))
            if reply.status != "accepted":
                return None
        return capture.key

    def _claim(self, sim, source, scope, *, emergency=True, authorize=True):
        now = sim.t
        claim_id = f"fixture-{len(self.claim_keys)+1}"
        body = dict(schema=MESSAGE_SCHEMA, message_id=claim_id, run_id=self.generation, source_id=source,
                    episode=sim.application_episode(source), created_at=now, transport_class="application_data",
                    semantic_class="emergency_claim" if emergency else "factual_claim", payload=dict(
                        schema=CLAIM_SCHEMA, claim_id=claim_id, event_type=COLLISION, predicate=COLLISION,
                        scope=asdict(scope), observed_at=now, valid_from=now, expires_at=now+8,
                        values={"blocked": True}, requested_urgency=emergency))
        rsu = sim.vehicles[source].rsu
        result = sim.send_application_message(source, rsu, json.dumps(body, separators=(",", ":")).encode())
        if result.claim is not None:
            self.claim_keys.append(result.claim.key)
            if authorize:
                self._grant(sim, result.claim)

    @staticmethod
    def _grant(sim, claim):
        rsu = sim.vehicles[claim.key.source_id].rsu
        if rsu is not None:
            sim.grant_application_criticality(claim.key, issuer=f"m4-demo-{rsu}", expires_at=claim.content.expires_at)

    def advance(self, sim):
        """Run after ordinary ticks. Synthetic labels stay in this research driver."""
        if self.finished or sim.traffic_generation != self.generation or not sim.running:
            return
        connected = tuple(v.id for v in sim.vehicles.values() if v.mobility_active and v.rsu)
        if len(connected) < 3:
            self.finished = sim.t > 40
            return
        now = sim.t
        if self.started is not None:
            if self.name == "clearance" and now >= self.started + .8:
                for source in connected[-2:]:
                    self._capture(sim, source, self._sensor(sim))
                for key in self.claim_keys:
                    claim = sim.application_claim(key)
                    if claim is not None:
                        self._grant(sim, claim)
                self.finished = True
            return
        if self.name == "low_doubt" and now < 19.5:
            return
        if self.name == "capacity" and now < 4.6:
            return
        self.started = now
        self.scope = self._scope(sim, connected[0])
        x0, y0, x1, y1 = self.scope.bounds
        obstacle = replace(self.scope, bounds=(x0+7, y0+7, x1-7, y1-7))
        events = ((ObstructionEvent(self.truth_id, obstacle, now, now+(.5 if self.name == "clearance" else 3)),)
                  if self.name in ("passive", "active", "visibility", "clearance") else ())
        if self.name == "low_doubt":
            for source in connected[-2:]:
                self._capture(sim, source, self._sensor(sim))
            for source in connected[:-2][:8]:
                self._claim(sim, source, self.scope, emergency=False, authorize=False)
        elif self.name == "capacity":
            for source in connected[-2:]:
                self._capture(sim, source, self._sensor(sim), publish=False)
            accepted_by_rsu = {}
            for n, source in enumerate(connected[:-2][:8]):
                rsu = sim.vehicles[source].rsu
                if accepted_by_rsu.get(rsu, 0) < 2:
                    scope = replace(self.scope, bounds=(x0+n/10, y0, x1, y1))
                    self._claim(sim, source, scope)
                    accepted_by_rsu[rsu] = accepted_by_rsu.get(rsu, 0) + 1
        else:
            from backend.security.m4.assessment import LineageKind, LineageLink

            for i, source in enumerate(connected[1:3]):
                noisy = self.name in ("shared_lineage", "independent_false") or (self.name == "conflict" and i == 0)
                sensor = self._sensor(sim, events, false_detection_probability=float(noisy),
                                      lifetime=.35 if self.name == "clearance" else 12)
                key = self._capture(sim, source, sensor, publish=self.name != "active" or i == 0,
                                    occluded=self.name == "visibility")
                if key is not None and self.name == "shared_lineage":
                    sim.annotate_live_verification_lineage(LineageLink(key, LineageKind.CAPTURE_CHAIN, "fixture-upstream"))
            self._claim(sim, connected[0], self.scope, authorize=self.name != "clearance")
        self.finished = self.name != "clearance"
