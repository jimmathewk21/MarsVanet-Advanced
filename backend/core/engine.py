"""Windows-native, discrete-event SDN-VANET teaching simulator.

All packet forwarding, radio coverage, traffic shaping and detection in this
module are SIMULATED. This does not instantiate OpenFlow switches or sockets.
The historical Mininet/OVS experiments remain the real OpenFlow evidence.
"""
from __future__ import annotations

from collections import Counter, deque
from copy import deepcopy
import math
import json
import random
import threading
from time import perf_counter_ns
from typing import Any

from backend.mobility.lanes import plan_vehicle, resolve_junctions, resolve_merges
from backend.mobility.layout import (
    HEIGHT, JUNCTION_GROUPS, JUNCTION_INTERVALS, LANE_ROUTES, ROUTES, RSUS, WIDTH,
    position_on_route, route_length,
)
from backend.network.vehicle import AssociationChange, Vehicle, dist
from backend.security.doubt.models import DoubtResult, DoubtSettings
from backend.security.doubt.observer import DoubtObserver
from backend.security.enforcement import Meter, decide
from backend.security.m1_static.rules import (
    NODE_IPS, PORTS, PRECEDENCE, analyze_rules, matches, packet_for, validate_packet, validate_rule,
)
from backend.security.m2_traffic.baseline import BaselineSettings, TrafficPreprocessing
from backend.security.m2_traffic.detector import Med2Config, detector_config, md
from backend.security.m2_traffic.evidence import EvidenceSettings, EvidenceStore
from backend.security.m2_traffic.features import TrafficFeatures
from backend.security.m2_traffic.preprocessing import TIME_EPSILON, motion_context
from backend.security.m2_traffic.windows import WindowLengths
from backend.core.m4_runtime import LiveRuntime
from backend.security.m4.claims import Provenance
from backend.security.m4.collection import CollectionResult, CollectionSettings, EvidenceCollection
from backend.security.m4.corroboration import assess_claim
from backend.security.m4.ingress import ApplicationIngress, ApplicationSettings, IngressResult
from backend.security.m4.manager import LiveVerification
from backend.security.m4.messages import APPLICATION_PORT, APPLICATION_TRAFFIC, MAX_MESSAGE_BYTES
from backend.security.m4.observations import Capture, SensorPose
from backend.security.m4.sessions import LiveVerificationSettings
from backend.security.m4.transport import MAX_OBSERVATION_BYTES, MAX_REPLY_BYTES, decode_query, decode_reply
from backend.security.m4.witnesses import WitnessEndpoint
from backend.security.m3_adaptive_trust.legacy import (
    check_motion, parse_safety_message, reputation_policy, update_reputation,
)
from backend.security.m3_adaptive_trust.reputation import (
    AdaptiveTrust, CONFIDENCE_INCREMENT, DEFAULT_RECOVERY_RATE, DEFAULT_RECOVERY_SECONDS,
)
from backend.security.verification.models import (
    ClaimObservation, SchedulerDecision, SchedulerSnapshot, VerificationCandidate, VerificationSettings,
)
from backend.security.verification.scheduler import VerificationScheduler
from backend.security.stage5.evidence import Settings as Stage5Settings
from backend.security.stage5.region import Incident as Stage5Incident
from backend.security.stage5.runtime import Stage5
from backend.storage.trust_profiles import SYNTHETIC_CATALOG, bounded

DEFAULT_CONFIG = {
    "base_pps": 120,
    "flood_pps": 320,
    "stage2_after_sec": 10.0,
    "block_duration_sec": 30.0,
    "m2_meter_kbps": 500,
    "m2_window_sec": 5.0,
    "m2_meter_lifetime_sec": 15.0,
    "m2_reset_sec": 30.0,
    "dense_pps": 90,
    "sparse_pps": 150,
    "handover_floor_pps": 150,
    "m2_monitored_rsu": "*",
    "radio_range": 185,
    "rsu_range": 330,
    "rsu_backhaul_mbps": 2.0,
    "max_reported_speed_kmh": 198,
    "max_acceleration_mps2": 8.0,
    "position_tolerance_m": 10.0,
    "reputation_penalty": 0.20,
    "recovery_every": 5,
    "recovery_gain": 0.02,
    "loss_probability": 0.01,
    "m1_enabled": True,
    "m2_enabled": True,
    "m3_enabled": True,
}
RULES_PRESET = [
    {"id": "rule-example", "priority": 800, "source": "V07", "traffic": "UDP_FLOOD", "rsu": "*",
     "action": "DROP", "rate_kbps": None, "enabled": False, "label": "Example: block V07 flood"},
]


class SimEngine:
    def __init__(self, seed: int = 14, mobility_model: str = "lane_v2", trust_catalog=SYNTHETIC_CATALOG,
                 *, traffic_windows: WindowLengths | None = None,
                 baseline_settings: BaselineSettings | None = None,
                 evidence_settings: EvidenceSettings | None = None,
                 doubt_settings: DoubtSettings | None = None,
                 verification_settings: VerificationSettings | None = None,
                 application_settings: ApplicationSettings | None = None,
                 collection_settings: CollectionSettings | None = None,
                 live_verification_settings: LiveVerificationSettings | None = None,
                 stage5_settings: Stage5Settings | None = None, stage5_authorities=(), stage5_models=None):
        if mobility_model not in ("lane_v2", "legacy"):
            raise ValueError('mobility_model must be lane_v2 or legacy')
        if verification_settings is not None and doubt_settings is None:
            raise ValueError("Verification scheduling requires the behavioral doubt observer")
        if collection_settings is not None and application_settings is None:
            raise ValueError("Evidence collection requires application ingress")
        if live_verification_settings is not None and (
                type(live_verification_settings) is not LiveVerificationSettings
                or collection_settings is None or verification_settings is None):
            raise ValueError("Live M4 requires explicit Stage 3 scheduling and Stage 4B/4C settings")
        self.mobility_model = mobility_model
        self.lock = threading.RLock()
        self.seed = seed
        self.rng = random.Random(seed)
        self.running = True
        self.speed_factor = 1.0
        self.t = 0.0
        self.tick_index = 0
        self.traffic_generation = 0
        self.next_traffic_settings = None
        self.next_verification_settings = None
        self.next_m4_settings = None
        self.next_stage5_enabled = None
        self.stage5_settings = stage5_settings or Stage5Settings()
        self.stage5_authorities = stage5_authorities
        self.stage5_models = stage5_models
        self.stage5 = None
        self.config = deepcopy(DEFAULT_CONFIG)
        self.trust_catalog = trust_catalog
        self.m2_config = detector_config(self.config)
        self.rules = deepcopy(RULES_PRESET)
        self.next_rule = 1
        self.scenario = "normal"
        self.mobility_mode = "builtin"
        self.sumo_bridge = None
        self.attacker = "V07"
        self.victim = "V02"
        self.vehicles: dict[str, Vehicle] = {}
        self.junction_claims = {}
        self.merge_claims = {}
        self.mobility_waits = {}
        self.rsus = deepcopy(RSUS)
        if self.mobility_model == 'lane_v2':
            # Dashboard gateways sit beside the carriageway, not on a lane.
            for rsu in self.rsus:
                rsu['y'] = 218.0 if rsu['id'] != 'RSU-3' else 475.0
        self.rsu_tokens = {r["id"]: self.config["rsu_backhaul_mbps"] * 125000 * .3 for r in self.rsus}
        self.rsu_meter_buckets = {r["id"]: {} for r in self.rsus}
        self.rsu_stats = {r['id']: Counter() for r in self.rsus}
        self.events: deque = deque(maxlen=180)
        self.event_sequence = 0
        self.flow_stats = {}
        self.last_decisions = {}
        self.pulses: deque = deque(maxlen=80)
        self.history: deque = deque(maxlen=90)
        self.outcomes: deque = deque(maxlen=60000)
        self.totals = Counter()
        self.reasons = Counter()
        self._history_acc = 0.0
        self.visual_rng = random.Random(seed)
        self.handover_times = deque()
        self._initialize_vehicles()
        self.configure_traffic_for_new_run(traffic_windows, baseline_settings, evidence_settings)
        self.configure_verification_for_new_run(doubt_settings, verification_settings)
        self.application_settings = application_settings
        self.collection_settings = collection_settings
        self.live_verification_settings = live_verification_settings
        self._begin_application_run()
        if stage5_settings is not None:
            self.configure_stage5_for_new_run(True)
        self._event("SYSTEM", "Unified SDN-VANET simulator ready", "info")
        self._event("SYSTEM", "12 vehicles online, 3 roadside units available", "info")

    def configure_verification_for_new_run(self, doubt_settings, verification_settings):
        """Initialize the optional Stage 3 components at a run boundary."""
        if verification_settings is not None and doubt_settings is None:
            raise ValueError("Verification scheduling requires the behavioral doubt observer")
        self.doubt_observer = DoubtObserver(doubt_settings) if doubt_settings is not None else None
        self.verification_scheduler = (
            VerificationScheduler(verification_settings, seed=self.seed,
                                  physical_max_age=doubt_settings.physical_max_age)
            if verification_settings is not None else None
        )
        self._reset_verification_observations()

    def verification_settings(self):
        return (
            self.doubt_observer.settings if self.doubt_observer is not None else None,
            self.verification_scheduler.settings if self.verification_scheduler is not None else None,
        )

    def configure_stage5_for_new_run(self, enabled):
        self.stage5 = (Stage5(self.traffic_generation, self.stage5_settings, authorities=self.stage5_authorities,
                              forest=self.stage5_models) if enabled else None)
        if self.stage5 is not None:
            self.stage5.presence(self, 0.)

    def stage5_component_result(self, requester_rsu, source):
        """The in-process simulation caller supplies its modeled RSU scope."""
        with self.lock:
            return self.stage5.component_result(requester_rsu, source) if self.stage5 is not None else None

    def submit_stage5_incident(self, authority, incident):
        """Trusted in-process adjudication only. No public write API."""
        with self.lock:
            return self.running and self.stage5 is not None and self.stage5.regions.admit(authority, incident, self.t)

    def submit_stage5_m4_incident(self, authority, key, session_id, severity):
        """Let a scoped adjudicator reuse retained independent M4 support."""
        with self.lock:
            if not self.running or self.stage5 is None or self.live_verification is None:
                return False
            outcome = next((item for item in self.live_verification.recent_outcomes()
                            if item.session.session_id == session_id and item.disposition == "CORROBORATED"), None)
            if outcome is None or outcome.assessment is None or outcome.assessment.scope is None:
                return False
            assessment = outcome.assessment
            x0, y0, x1, y1 = assessment.scope.lane.bounds
            zones = {self.trust_catalog.lookup(x, y)[0].zone for x in (x0, x1) for y in (y0, y1)}
            if len(zones) != 1 or "fallback" in zones:
                return False
            roots = []
            for group in assessment.groups:
                root = group.representative
                if (group.direction == 1 and group.full_coverage and not group.disputed
                        and all(source != root.source_id for source, _, _ in roots)):
                    root_id = f"{root.run_id}/{root.episode}/{root.capture_id}"
                    roots.append((root.source_id, root_id, root_id))
                    if len(roots) == 8:
                        break
            try:
                incident = Stage5Incident(zones.pop(), key, assessment.scope.start, severity, tuple(roots),
                                          "scoped_adjudication_with_m4_support")
            except ValueError:
                return False
            return self.stage5.regions.admit(authority, incident, self.t)

    def configure_traffic_for_new_run(self, traffic_windows, baseline_settings, evidence_settings):
        """Initialize the observation pipeline during engine construction or server startup."""
        self.traffic_features = (TrafficFeatures(self.vehicles, traffic_windows)
                                 if traffic_windows is not None else None)
        self._collect_traffic_motion()
        if baseline_settings is not None and self.traffic_features is None:
            raise ValueError("Traffic preprocessing requires traffic windows")
        self.traffic_preprocessing = (
            TrafficPreprocessing(self.traffic_features, baseline_settings)
            if baseline_settings is not None else None
        )
        if evidence_settings is not None and self.traffic_preprocessing is None:
            raise ValueError("Traffic evidence requires traffic preprocessing")
        self.traffic_evidence = EvidenceStore(evidence_settings) if evidence_settings is not None else None

    def traffic_settings(self):
        return (
            self.traffic_features.lengths if self.traffic_features is not None else None,
            self.traffic_preprocessing.settings if self.traffic_preprocessing is not None else None,
            self.traffic_evidence.settings if self.traffic_evidence is not None else None,
        )

    def _fresh_run(self):
        windows, baseline, evidence = self.next_traffic_settings or self.traffic_settings()
        return SimEngine(seed=self.seed, mobility_model=self.mobility_model, trust_catalog=self.trust_catalog,
                         traffic_windows=windows, baseline_settings=baseline, evidence_settings=evidence)

    def _reset_traffic_evidence(self, fresh):
        self.traffic_generation += 1
        if self.traffic_evidence is not None and fresh.traffic_evidence is not None and (
                self.traffic_evidence.settings == fresh.traffic_evidence.settings):
            self.traffic_evidence.clear()
        else:
            self.traffic_evidence = fresh.traffic_evidence
            if self.traffic_evidence is not None:
                self.traffic_evidence.generation = self.traffic_generation

    def _initialize_vehicles(self):
        positions = [(0, .05), (1, .58), (2, .13), (0, .45), (1, .12), (2, .65),
                     (0, .26), (1, .72), (0, .77), (2, .88), (1, .35), (0, .92)]
        for i, (route, frac) in enumerate(positions, 1):
            v = Vehicle(f"V{i:02}", route, route_length(ROUTES[route]) * frac, 48 + ((i * 17) % 39))
            v.cruise_speed = v.speed
            if self.mobility_model == 'lane_v2':
                v.progress = LANE_ROUTES[route].length * frac
                v.x, v.y, v.angle = LANE_ROUTES[route].pose(v.progress)
            else:
                v.x, v.y, _, v.angle = position_on_route(ROUTES[route], v.progress)
            self.vehicles[v.id] = v
        self._associate(initial=True)
        self._record_motion()

    def _event(self, kind: str, msg: str, level: str = "info", *, vehicle=None, origin=None, details=None):
        self.event_sequence += 1
        vehicle = vehicle or next((node for node in self.vehicles if msg.startswith(node+':')), None)
        origin = origin or (('User' if kind.endswith('RULE') else 'M1') if kind.startswith('M1') else (
            'M2' if kind.startswith('M2') else 'M3' if kind.startswith('M3') else
            'Mobility' if kind in ('HANDOVER','RADIO','MOBILITY') else 'System'))
        self.events.appendleft({"id": self.event_sequence, "time": round(self.t, 3),
                                "kind": kind, "message": msg, "level": level,
                                "vehicle": vehicle, "origin": origin, "details": dict(details or {},message=msg)})

    def _associate(self, initial=False):
        for v in self.vehicles.values():
            if v.adaptive_trust is None and v.mobility_active and self.config.get('trust_mode') == 'adaptive':
                profile, _ = self.trust_catalog.lookup(v.x, v.y)
                self._initialize_trust(v, profile)
            within = [r for r in self.rsus if v.mobility_active and dist(r, vars(v)) <= self.config["rsu_range"]]
            near = min(within, key=lambda r: dist(r, vars(v)), default=None)
            if self.mobility_model == 'lane_v2' and near:
                current = next((r for r in within if r['id'] == v.rsu), None)
                if current and dist(current, vars(v)) < dist(near, vars(v)) + 12:
                    near = current  # 12-m overlap hysteresis; never extends coverage.
            next_rsu = near["id"] if near else None
            if next_rsu != v.rsu:
                triggered = perf_counter_ns()
                prev = v.rsu
                transfer_initiated = perf_counter_ns()
                v.association_epoch += 1
                previous_rsu = prev or (v.last_rsu if v.disconnected_at is not None
                                       and self.t - v.disconnected_at <= 5.0 else None)
                if previous_rsu is not None and next_rsu is not None and previous_rsu != next_rsu:
                    if not initial:
                        v.handovers += 1
                        self.totals["handovers"] += 1
                        self.handover_times.append(self.t)
                        self._event("HANDOVER", f"{v.id}: {previous_rsu} → {next_rsu}", "info",
                                    vehicle=v.id,details={'from_rsu':previous_rsu,'to_rsu':next_rsu})
                elif not initial:
                    self._event("RADIO", f"{v.id}: {'connected to ' + next_rsu if next_rsu else 'outside RSU coverage'}", "info")
                if next_rsu is None:
                    v.last_rsu, v.disconnected_at = prev, self.t
                else:
                    v.last_rsu, v.disconnected_at = next_rsu, None
                v.rsu = next_rsu
                v.association_change = AssociationChange(prev, self.t, triggered, transfer_initiated,
                                                         perf_counter_ns())

    def _collect_traffic_motion(self):
        if self.traffic_features is None:
            return
        counts = Counter(v.rsu for v in self.vehicles.values() if v.rsu and v.mobility_active)
        for v in self.vehicles.values():
            zone = self.trust_catalog.lookup(v.x, v.y)[0].zone if v.mobility_active else None
            self.traffic_features.observe_motion(
                self.t, v.id, active=v.mobility_active, speed_mps=v.speed / 3.6, rsu=v.rsu,
                zone=zone, associated_count=counts[v.rsu] if v.rsu else None, handovers=v.handovers,
            )

    def traffic_snapshot(self, vehicle_id):
        """Read experimental rolling observations without modifying security state."""
        with self.lock:
            if self.traffic_features is None:
                return None
            return self.traffic_features.snapshot(vehicle_id, self.t)

    def preprocessed_traffic(self, vehicle_id):
        """Internal Stage 2B read interface. Does not update the reference."""
        with self.lock:
            if self.traffic_preprocessing is None:
                return None
            return deepcopy(self.traffic_preprocessing.latest.get(vehicle_id))

    def latest_traffic_evidence(self, vehicle_id, window="medium"):
        """Internal immutable Stage 2C result. None means no usable cached observation."""
        with self.lock:
            if self.traffic_evidence is not None:
                entry = self.traffic_evidence.latest(vehicle_id, window, self.t)
                vehicle = self.vehicles.get(vehicle_id)
                if entry and vehicle and vehicle.mobility_active and vehicle.rsu == entry.context.rsu:
                    zone = self.trust_catalog.lookup(vehicle.x, vehicle.y)[0].zone
                    if (zone if zone != "fallback" else None) == entry.context.region:
                        return entry
            return None

    def _current_traffic_sample(self, vehicle, region):
        """Share the Stage 2D medium-sample guards under the engine lock."""
        if self.traffic_features is None:
            return "collection_disabled", None, None
        record = self.traffic_features.vehicles[vehicle.id]
        if record.since is None:
            return "awaiting_observation", None, None
        preprocessing = self.traffic_preprocessing
        if preprocessing is None:
            return "preprocessing_disabled", None, None
        reading = preprocessing.latest.get(vehicle.id)
        if reading is None or reading["time"] < record.since:
            return "awaiting_observation", None, None
        if (reading["context"].region != region or reading["context"].rsu != vehicle.rsu
                or motion_context(record.motion).rsu != vehicle.rsu
                or preprocessing.context_changed_since(vehicle.id, reading["time"])):
            return "context_transition", None, None
        age = self.t - reading["time"]
        if age < 0 or age > reading["window_seconds"] + TIME_EPSILON:
            return "stale_evidence", None, None
        entry = self.latest_traffic_evidence(vehicle.id)
        if self.traffic_evidence is not None and (entry is None or entry.time != reading["time"]):
            return "awaiting_observation", None, None
        return "available", reading, entry

    def _sync_doubt_presence(self):
        self.doubt_observer.sync_presence(
            tuple(vehicle.id for vehicle in self.vehicles.values() if vehicle.mobility_active), self.t)

    def _begin_observation_run(self):
        pending = self.next_verification_settings
        if pending is not None and pending != self.verification_settings():
            self.configure_verification_for_new_run(*pending)
        else:
            self._reset_verification_observations()
        if self.next_m4_settings is None:
            self._begin_application_run()
        else:
            self.configure_m4_for_new_run(*self.next_m4_settings)
        enabled = self.next_stage5_enabled if self.next_stage5_enabled is not None else self.stage5 is not None
        self.configure_stage5_for_new_run(enabled)

    def _reset_verification_observations(self):
        if self.doubt_observer is not None:
            self.doubt_observer.begin_run(self.traffic_generation)
            self._sync_doubt_presence()
        if self.verification_scheduler is not None:
            self.verification_scheduler.begin_run(self.traffic_generation)

    def _evaluate_doubt(self, vehicle, *, publish=False):
        zone = self.trust_catalog.lookup(vehicle.x, vehicle.y)[0].zone
        region = None if zone == "fallback" else zone
        preprocessing = self.traffic_preprocessing
        reference_max_age = None
        if self.traffic_evidence is not None:
            status, _, traffic = self._current_traffic_sample(vehicle, region)
            reference_max_age = (preprocessing.frozen or preprocessing.settings).max_age
        else:
            traffic = None
            status = ("collection_disabled" if self.traffic_features is None else
                      "preprocessing_disabled" if preprocessing is None else "structured_evidence_disabled")
        return self.doubt_observer.evaluate(
            vehicle.id, self.t, traffic=traffic, traffic_status=status, reference_max_age=reference_max_age,
            rsu=vehicle.rsu, region=region, trust_mode=self.config.get("trust_mode", "legacy"),
            m3_enabled=self.config["m3_enabled"], publish=publish,
        )

    def latest_doubt(self, vehicle_id: str) -> DoubtResult | None:
        """Read current evidence without advancing the simulation or changing observations."""
        with self.lock:
            vehicle = self.vehicles.get(vehicle_id)
            if self.doubt_observer is None or vehicle is None or not vehicle.mobility_active:
                return None
            return self.doubt_observer.cached(vehicle_id, self.t) or self._evaluate_doubt(vehicle)

    def _verification_results(self):
        return tuple(self.doubt_observer.cached(vehicle.id, self.t) or self._evaluate_doubt(vehicle)
                     for vehicle in self.vehicles.values() if vehicle.mobility_active)

    def submit_verification_claim(self, claim: ClaimObservation, *, authority: str) -> SchedulerDecision | None:
        """Accept an explicit claim observation from a trusted in-process adapter."""
        with self.lock:
            if self.verification_scheduler is None:
                return None
            return self.verification_scheduler.submit_claim(
                self.t, claim, authority=authority, results=self._verification_results())

    def verification_snapshot(self) -> SchedulerSnapshot | None:
        """Read current pending candidates and bounded scheduler accounting."""
        with self.lock:
            if self.verification_scheduler is None:
                return None
            return self.verification_scheduler.snapshot(self.t, self._verification_results())

    def dispatch_verification_candidates(self) -> tuple[VerificationCandidate, ...]:
        """Hand the next budgeted candidates to an in-process consumer."""
        with self.lock:
            if self.verification_scheduler is None or not self.running:
                return ()
            return self.verification_scheduler.dispatch(self.t, self._verification_results())

    def _begin_application_run(self):
        self.application_ingress = None
        self.evidence_collection = None
        self.live_verification = None
        if self.application_settings is not None:
            self.application_ingress = ApplicationIngress(self.application_settings, self.seed, self.traffic_generation)
            if self.collection_settings is not None:
                self.evidence_collection = EvidenceCollection(self.collection_settings, self.seed, self.traffic_generation)
                if self.live_verification_settings is not None and self.verification_scheduler is not None:
                    self.live_verification = LiveVerification(self.live_verification_settings, self.traffic_generation)
            self._sync_application_presence()

    def m4_settings(self):
        return self.application_settings, self.collection_settings, self.live_verification_settings

    def configure_m4_for_new_run(self, application, collection, live):
        if collection is not None and application is None:
            raise ValueError("Evidence collection requires application ingress")
        if live is not None and collection is None:
            raise ValueError("Live M4 requires evidence collection")
        self.application_settings, self.collection_settings, self.live_verification_settings = application, collection, live
        self._begin_application_run()

    def _sync_application_presence(self):
        if self.application_ingress is not None:
            self.application_ingress.sync_presence(
                tuple(v.id for v in self.vehicles.values() if v.mobility_active), self.t)
            if self.evidence_collection is not None:
                self.evidence_collection.prune(self.t, self._witness_endpoints())

    def _witness_endpoints(self):
        return {v.id: WitnessEndpoint(v.id, self.application_ingress.episode(v.id), v.rsu)
                for v in self.vehicles.values() if v.mobility_active}

    def sensor_pose(self, source):
        """Pose metadata for an external sensor harness. No event state is supplied."""
        with self.lock:
            if self.evidence_collection is None or not self.running:
                return None
            vehicle = self.vehicles.get(source)
            episode = self.application_ingress.episode(source)
            if vehicle is None or episode is None:
                return None
            return SensorPose(self.traffic_generation, source, episode, self.t, (vehicle.x, vehicle.y, vehicle.angle % 360))

    def retain_sensor_capture(self, capture):
        """Supply a local capture from a trusted in-process research sensor."""
        with self.lock:
            status = self._reserve_collection(capture=True)
            if status or type(capture) is not Capture:
                return status or "invalid_capture"
            presence = self.application_ingress.presence(capture.key.source_id)
            return self.evidence_collection.retain_capture(capture, presence, self.t)

    def passive_evidence(self, claim_key):
        with self.lock:
            claim = self.application_claim(claim_key)
            return (self.evidence_collection.store.find(claim, self.t)
                    if self.evidence_collection is not None and claim is not None else None)

    def potential_witnesses(self, claim_key):
        with self.lock:
            claim = self.application_claim(claim_key)
            return (self.evidence_collection.discover(claim, self._witness_endpoints(), self.t)
                    if self.evidence_collection is not None and claim is not None else ())

    def _reserve_collection(self, *, capture=False):
        if self.evidence_collection is None:
            return "disabled"
        if not self.running:
            return "paused"
        if not self.evidence_collection.reserve(self.tick_index, capture=capture):
            return "tick_capacity"
        return None

    def send_witness_query(self, rsu, claim_key, wire):
        """Explicit I2V query offer. Only successful delivery creates an outstanding query."""
        with self.lock:
            status = self._reserve_collection()
            if status:
                return CollectionResult(status)
            try:
                query = decode_query(wire)
            except (TypeError, ValueError):
                return CollectionResult("invalid_payload")
            claim = self.application_claim(claim_key)
            if claim is None or rsu not in self.rsu_tokens:
                return CollectionResult("invalid_query_context")
            collector = self.evidence_collection
            status = collector.prepare_query(query, claim, self._witness_endpoints(), self.t)
            if status != "prepared":
                return CollectionResult(status)
            if not self._send(rsu, query.witness_id, APPLICATION_TRAFFIC, len(wire), radio_rng=collector.radio_rng):
                return CollectionResult("not_delivered")
            collector.delivered_query(query, self.t)
            return CollectionResult("delivered")

    def build_witness_reply(self, witness, query_id):
        with self.lock:
            if self.evidence_collection is None or not self.running:
                return None
            return self.evidence_collection.build_reply(
                query_id, witness, self.application_ingress.episode(witness), self.t)

    def send_witness_reply(self, source, rsu, wire):
        with self.lock:
            live = self.live_verification
            if live is None or not self.running:
                return self._send_evidence(source, rsu, wire, reply=True)
            try:
                reply = decode_reply(wire)
            except (TypeError, ValueError):
                return CollectionResult("invalid_payload")
            if not live.manages_reply(reply.query_id):
                return self._send_evidence(source, rsu, wire, reply=True)
            status = live.check_reply_offer(reply, source, self.application_ingress.episode(source), len(wire),
                                            LiveRuntime(self))
            if status:
                return CollectionResult(status)
            result = self._send_evidence(source, rsu, wire, reply=True)
            live.record_reply(reply, len(wire), result, self.t)
            return result

    def send_observation(self, source, rsu, wire, *, relay=False):
        return self._send_evidence(source, rsu, wire, relay=relay)

    def _send_evidence(self, source, rsu, wire, *, reply=False, relay=False):
        with self.lock:
            status = self._reserve_collection()
            if status:
                return CollectionResult(status)
            limit = MAX_REPLY_BYTES if reply else MAX_OBSERVATION_BYTES
            if type(wire) is not bytes or not 1 <= len(wire) <= limit:
                return CollectionResult("invalid_payload")
            episode = self.application_ingress.episode(source)
            if episode is None or rsu not in self.rsu_tokens or type(relay) is not bool:
                return CollectionResult("invalid_endpoint")
            collector = self.evidence_collection
            if not self._send(source, rsu, APPLICATION_TRAFFIC, len(wire), radio_rng=collector.radio_rng):
                return CollectionResult("not_delivered")
            receipt = Provenance(source, episode, rsu, self.t)
            if reply:
                return collector.receive_reply(wire, receipt, self.t)
            return collector.receive_observation(wire, receipt, self.t, relay=relay)

    def send_application_message(self, source, destination, wire, *, relayed=False):
        """Offer one bounded application datagram from a simulator-owned endpoint."""
        with self.lock:
            ingress = self.application_ingress
            if ingress is None:
                return IngressResult("disabled")
            if not self.running:
                return IngressResult("paused")
            if not ingress.reserve_offer(self.tick_index):
                return IngressResult("tick_capacity")
            if type(wire) is not bytes or not 1 <= len(wire) <= MAX_MESSAGE_BYTES:
                return IngressResult("invalid_payload")
            if type(relayed) is not bool or ingress.episode(source) is None or destination not in self.rsu_tokens:
                return IngressResult("invalid_endpoint")
            if not self._send(source, destination, APPLICATION_TRAFFIC, len(wire)):
                return IngressResult("not_delivered")
            return ingress.receive_delivered(wire, sender=source, rsu=destination, now=self.t, relayed=relayed)

    def application_episode(self, source):
        with self.lock:
            return self.application_ingress.episode(source) if self.application_ingress is not None else None

    def application_claim(self, key):
        with self.lock:
            return self.application_ingress.claim(key, self.t) if self.application_ingress is not None else None

    def application_claims_for_source(self, source, episode):
        with self.lock:
            return (self.application_ingress.claims_for_source(source, episode, self.t)
                    if self.application_ingress is not None else ())

    def grant_application_criticality(self, key, *, issuer, expires_at):
        """Explicit in-process action by an issuer configured for this run."""
        with self.lock:
            if self.application_ingress is None or not self.running:
                return None
            origin = self.vehicles.get(key.source_id)
            claim = self.application_ingress.grant_criticality(
                key, issuer=issuer, current_rsu=origin.rsu if origin else None, now=self.t, expires_at=expires_at)
            if claim is not None and self.live_verification is not None:
                handoff = self.application_critical_handoff(key)
                decision = self.submit_verification_claim(handoff.observation, authority=handoff.authority)
                self.live_verification.critical_admission(decision.outcome)
            return claim

    def live_verification_snapshot(self):
        """Return an immutable read-only internal view for tests and future projections."""
        with self.lock:
            return self.live_verification.snapshot(self.t) if self.live_verification is not None else None

    def annotate_live_verification_lineage(self, link):
        """Optional trusted in-process annotation on a previously delivered observation root."""
        with self.lock:
            live = self.live_verification
            if live is None:
                return "disabled"
            if not self.running:
                return "paused"
            return live.annotate_lineage(link, LiveRuntime(self))

    def application_critical_handoff(self, key):
        """Read the future Stage 3 input. No scheduler submission occurs here."""
        with self.lock:
            if self.application_ingress is None:
                return None
            origin = self.vehicles.get(key.source_id)
            return self.application_ingress.critical_handoff(
                key, current_rsu=origin.rsu if origin else None, now=self.t)

    def freeze_traffic_reference(self):
        """Pin the current reference and stop further fitting for this run."""
        with self.lock:
            if self.traffic_preprocessing is None:
                raise ValueError("Traffic preprocessing is disabled")
            return self.traffic_preprocessing.freeze_reference(self.t)

    def _collect_safety(self, source_id, result, *, adaptive=False, severity=None):
        if self.traffic_features is not None:
            self.traffic_features.observe_safety(self.t, source_id, result, adaptive=adaptive,
                                                 severity=severity)

    def _capture_physical_check(self, vehicle, message, previous, result):
        self.doubt_observer.capture_check(
            vehicle.id, self.t, message.timestamp, previous.timestamp if previous is not None else None,
            consistent=result.consistent, reason=result.reason, severity=result.severity,
        )

    def _threshold(self, v: Vehicle) -> int:
        return self._threshold_context(v)[0]

    def _prune_handover_window(self, cutoff):
        while self.handover_times and self.handover_times[0] < cutoff:
            self.handover_times.popleft()

    def _threshold_context(self, v, *, prune=True):
        cfg = self.m2_config
        neighbors = [other for other in self.vehicles.values()
                     if v.rsu and other.rsu == v.rsu]
        sample = ({'time': self.t, 'vehicle_count': len(neighbors),
                   'average_speed': sum(other.speed / 3.6 for other in neighbors) / len(neighbors)}
                  if neighbors else None)
        cutoff = self.t - cfg.handover_window_seconds
        if prune:
            self._prune_handover_window(cutoff)
            count = len(self.handover_times)
        else:
            count = sum(time >= cutoff for time in self.handover_times)
        churn = count * 60 / cfg.handover_window_seconds
        threshold, reason = md.select_threshold(cfg, sample, churn)
        return threshold, reason

    def _move(self, dt: float):
        if self.mobility_mode == "sumo" and self.sumo_bridge is None:
            raise ConnectionError('SUMO is disconnected; reconnect or select built-in mobility')
        if self.mobility_mode == "sumo":
            updates = self.sumo_bridge.step(dt)
            for v in self.vehicles.values():
                v.mobility_active = v.id in updates
                if not v.mobility_active:
                    v.speed, v.movement = 0, 'not present in SUMO'
            for vid, pos in updates.items():
                if vid in self.vehicles:
                    v = self.vehicles[vid]
                    v.x, v.y = pos["x"], pos["y"]
                    v.angle, v.speed = pos["angle"], pos["speed"]
                    v.movement = 'stopped' if v.speed < .5 else 'SUMO driving'
        elif self.mobility_model == 'lane_v2':
            vehicles = list(self.vehicles.values())
            plans = {v.id: plan_vehicle(v, vehicles, LANE_ROUTES[v.route], self.t, dt, self.seed)
                     for v in vehicles}
            resolve_junctions(vehicles, LANE_ROUTES, plans, JUNCTION_INTERVALS,
                              self.junction_claims, self.mobility_waits, self.t, dt,
                              JUNCTION_GROUPS)
            resolve_merges(vehicles, LANE_ROUTES, plans, self.mobility_waits,
                           self.merge_claims, self.t, dt)
            for v in vehicles:
                plan = plans[v.id]
                v.mobility_active = True
                v.speed, v.movement = plan.speed, plan.status
                v.committed_junction = plan.committed_junction
                v.progress += plan.distance
                v.x, v.y, v.angle = LANE_ROUTES[v.route].pose(v.progress)
        else:
            for v in self.vehicles.values():
                # 1 simulation coordinate unit = approximately 1 meter.
                v.progress += (v.speed / 3.6) * dt
                v.x, v.y, _, v.angle = position_on_route(ROUTES[v.route], v.progress)
        self._associate()
        self._record_motion()

    def _record_motion(self):
        for v in self.vehicles.values():
            if v.mobility_active:
                v.motion_trace.append({'time': round(self.t, 4), 'x': round(v.x, 2),
                                       'y': round(v.y, 2), 'angle': round(v.angle, 2), 'rsu': v.rsu})
            else:
                v.motion_trace.clear()

    def _check_safety_message(self, v: Vehicle, report: dict) -> tuple[bool, str]:
        """Compatibility helper; UI speed_kmh reports convert to original m/s."""
        try:
            message = self._parse_report(report)
            if message.vehicle_id != v.id:
                return False, 'Identity mismatch'
            previous = self._parse_report(v.last_report) if v.last_report else None
            result = check_motion(message, previous, self.config)
            return result.consistent, result.reason
        except ValueError:
            return False, 'Invalid safety JSON'

    @staticmethod
    def _parse_report(report):
        canonical = dict(report)
        if 'speed_kmh' in canonical and 'speed' not in canonical:
            canonical['speed'] = canonical.pop('speed_kmh') / 3.6
        return parse_safety_message(json.dumps(canonical).encode('utf-8'))

    def receive_safety_message(self, source_id, payload):
        """Controller ingress after simulated delivery, with source/ID binding."""
        with self.lock:
            try:
                message = parse_safety_message(payload)
            except ValueError as error:
                self._collect_safety(source_id, 'malformed')
                if self.doubt_observer is not None:
                    kind = "INVALID_TIMESTAMP" if str(error).startswith("timestamp ") else "MALFORMED_REPORT"
                    self.doubt_observer.capture_diagnostic(source_id, self.t, kind)
                self.totals['rejected_safety'] += 1
                self._event('M3 · INPUT', str(error), 'warning')
                return None
            v = self.vehicles.get(source_id)
            if v is None or message.vehicle_id != source_id:
                self._collect_safety(source_id, 'identity_rejected')
                if self.doubt_observer is not None:
                    self.doubt_observer.capture_diagnostic(source_id, self.t, "IDENTITY_REJECTED")
                self.totals['rejected_safety'] += 1
                self._event('M3 · IDENTITY', 'Unknown or mismatched safety source', 'warning')
                return None
            if not self.config['m3_enabled']:
                self._collect_safety(source_id, 'unchecked')
                return None
            if self.config.get('trust_mode') == 'adaptive':
                return self._receive_adaptive(v, message)
            previous = self._parse_report(v.last_report) if v.last_report else None
            result = check_motion(message, previous, self.config)
            v.last_safety_valid = result.consistent
            v.last_invalid_reason = '' if result.consistent else result.reason
            if result.consistent:
                v.last_report = dict(vars(message))
            self._observe_reputation(v, not result.consistent, result.reason, result.severity)
            self.totals['observed_safety'] += 1
            self._collect_safety(source_id, 'consistent' if result.consistent else 'inconsistent',
                                 severity=result.severity)
            if self.doubt_observer is not None:
                self._capture_physical_check(v, message, previous, result)
            if self.stage5 is not None:
                self.stage5.observe(v.id, message, previous, result, self)
            return result

    @staticmethod
    def _initialize_trust(v, profile):
        if v.adaptive_trust is None:
            v.adaptive_trust = AdaptiveTrust(profile.prior, profile.prior)

    def _receive_adaptive(self, v, message):
        if not v.mobility_active:
            self._collect_safety(v.id, 'inactive', adaptive=True)
            self.totals['rejected_safety'] += 1
            return None
        # Select the zone using modeled mobility, independent of the claim.
        profile, fallback = self.trust_catalog.lookup(v.x, v.y)
        self._initialize_trust(v, profile)
        trust = v.adaptive_trust
        if message.timestamp <= trust.latest_timestamp:
            self._collect_safety(v.id, 'duplicate' if message.timestamp == trust.latest_timestamp
                                 else 'older_timestamp', adaptive=True)
            self.totals['duplicate_safety'] += 1
            if self.doubt_observer is not None:
                kind = "DUPLICATE_REPORT" if message.timestamp == trust.latest_timestamp else "OLDER_REPORT"
                self.doubt_observer.capture_diagnostic(v.id, self.t, kind, message.timestamp)
            return None
        if not 0 <= message.timestamp <= self.t + .000051:
            self._collect_safety(v.id, 'future_timestamp', adaptive=True)
            self.totals['rejected_safety'] += 1
            if self.doubt_observer is not None:
                self.doubt_observer.capture_diagnostic(v.id, self.t, "INVALID_TIMESTAMP", message.timestamp)
            return None
        previous = trust.previous_report
        result = check_motion(message, previous, self.config)
        if result.consistent:
            trust.previous_report = message
        before_policy = self._m3_policy(v)
        decision = trust.observe(result, message.timestamp, self.t, profile, fallback,
                                 self.config.get('trust_recovery_seconds', DEFAULT_RECOVERY_SECONDS),
                                 self.config.get('trust_recovery_rate', DEFAULT_RECOVERY_RATE),
                                 self.config.get('trust_confidence_gain', CONFIDENCE_INCREMENT))
        self.totals['observed_safety'] += 1
        self._collect_safety(v.id, 'consistent' if result.consistent else 'inconsistent',
                             adaptive=True, severity=result.severity)
        if not result.consistent:
            self.totals['invalid_safety'] += 1
        if not result.consistent or decision['delta'] or self._m3_policy(v) != before_policy:
            self._event('M3 · ADAPTIVE', f'{v.id}: {decision["explanation"]} ({trust.score:.3f})',
                        'info' if result.consistent else 'warning', vehicle=v.id, details=decision)
        if self.doubt_observer is not None:
            self._capture_physical_check(v, message, previous, result)
        if self.stage5 is not None:
            self.stage5.observe(v.id, message, previous, result, self)
        return result

    def _m3_policy(self, v):
        if self.config.get('trust_mode') == 'adaptive':
            trust = v.adaptive_trust
            if trust is None or not trust.confirmed:
                return None, trust.classification if trust else 'PROVISIONAL'
            return reputation_policy(trust.score)
        return reputation_policy(v.reputation)

    def _trust_snapshot(self, v):
        trust = v.adaptive_trust
        profile, fallback = self.trust_catalog.lookup(v.x, v.y)
        return dict(profile.evidence(), fallback_reason=fallback,
                    initial_prior=trust.initial_prior if trust else None,
                    reputation=trust.score if trust else None, confidence=trust.confidence if trust else 0,
                    classification=trust.classification if trust else 'PROVISIONAL',
                    latest=deepcopy(trust.latest) if trust else None)

    def _send_safety(self, v: Vehicle, is_misinfo: bool, timestamp: float | None = None):
        report = {"vehicle_id": v.id, "timestamp": round(self.t if timestamp is None else timestamp, 4),
                  "x": round(v.x, 2), "y": round(v.y, 2), "speed": v.speed / 3.6}
        if is_misinfo:
            report["speed"] = 280.0 / 3.6
        # Only controller-bound safety reports delivered to an associated RSU
        # update the centralized reputation. Peer copies never double-count.
        observed = v.rsu and self._send(v.id, v.rsu, "SAFETY", 220)
        if observed:
            self.receive_safety_message(v.id, json.dumps(report).encode('utf-8'))
        elif self.doubt_observer is not None:
            decision = self.last_decisions.get(v.id, {})
            outcome = decision.get("outcome", "NO_DELIVERY_RECORD") if v.rsu else "NO_ASSOCIATION"
            policy_censored = outcome in ("M1_STATIC_DROP", "M2_TEMP_BLOCK", "RATE_LIMIT")
            self.doubt_observer.capture_diagnostic(
                v.id, self.t, "POLICY_CENSORED" if policy_censored else "SAFETY_NOT_DELIVERED",
                source_reason=outcome,
            )
        closest = min((other for other in self.vehicles.values()
                       if other.id != v.id and dist(vars(v), vars(other)) <= self.config["radio_range"]),
                      key=lambda other: dist(vars(v), vars(other)), default=None)
        if closest: self._send(v.id, closest.id, "SAFETY", 220)

    def _observe_reputation(self, v: Vehicle, bad: bool, reason: str = "invalid report", severity=1.0):
        if not self.config["m3_enabled"]: return
        before_score = v.reputation
        before_rate, before_state = reputation_policy(v.reputation)
        v.reputation, v.valid_streak = update_reputation(
            v.reputation, v.valid_streak, not bad, severity, self.config)
        if bad:
            self.totals["invalid_safety"] += 1
            self._event('M3 · INVALID',f'{v.id}: {reason}; severity {severity:.2f}','warning',
                        vehicle=v.id,details={'severity':severity,'reason':reason})
        if before_score != v.reputation:
            self._event('M3 · SCORE',f'{v.id}: reputation {before_score:.3f} → {v.reputation:.3f}',
                        'warning' if bad else 'success',vehicle=v.id,details={'before':before_score,'after':v.reputation})
        after_rate, after_state = reputation_policy(v.reputation)
        if after_state != before_state:
            self._event("M3 · REPUTATION", f"{v.id}: {before_state} → {after_state} (trust {v.reputation:.2f})" +
                        (f" · meter {after_rate} kbps" if after_rate else " · meter removed"),
                        "danger" if bad else "success")
        elif bad and (self.tick_index % 8 == 0):
            self._event("M3 · PLAUSIBILITY", f"{v.id}: {reason} · trust {v.reputation:.2f}", "warning")

    def _reset_m2(self, v, reason):
        v.detector = md.SourceState()
        v.rate_tracker = md.PacketRateTracker(self.config['m2_window_sec'])
        v.tx_times.clear()
        v.m2_stage, v.high_since, v.blocked_until = 'NORMAL', None, 0
        v.meter_expires, v.m2_counter, v.m2_sample, v.m2_rate = 0, 0, None, 0
        v.rate_above = None
        v.meter_buckets.pop(('m2', 'm2'), None)
        self._event('M2 · RECOVERY', f'{v.id}: {reason}', 'success')

    def _detect_attack(self, v: Vehicle, observe=False):
        """Original M2 decisions, with simulated flow expiry and raw counters.

        NORMAL uses its actual sliding tracker. METER uses one-second counter
        deltas before policy drops, as the original controller's stats adapter
        intends. BLOCK hides dropped packets from observation and self-expires.
        """
        if not self.config['m2_enabled']:
            return
        cfg = self.m2_config
        if v.m2_stage == 'BLOCK':
            if self.t < v.blocked_until:
                return
            threshold, _ = self._threshold_context(v)
            decision = md.decide(v.detector, 0, threshold, self.t, cfg)
            if decision.action == md.ACTION_RESET:
                self._reset_m2(v, 'temporary block expired; resume observation')
            else:
                return
        if v.m2_stage == 'METER' and self.t >= v.meter_expires:
            self._reset_m2(v, 'Stage 1 flow lifetime expired (original adapter recovery)')
        if v.m2_stage == 'METER':
            if observe:
                v.m2_counter += 1
            if self.t + 1e-9 < v.m2_next_poll:
                return
            v.m2_next_poll = self.t + 1.0
            previous = v.m2_sample
            v.m2_sample = (v.m2_counter, self.t)
            if previous is None:
                return  # First statistics sample establishes a baseline.
            elapsed = self.t - previous[1]
            if elapsed <= 0 or v.m2_counter < previous[0]:
                return
            rate = (v.m2_counter - previous[0]) / elapsed
        elif observe:
            v.rate_tracker.window_seconds = cfg.window_seconds
            v.rate_tracker.add(self.t)
            v.tx_times.append(self.t)
            rate = v.rate_tracker.rate(self.t)
        else:
            v.m2_rate = v.rate_tracker.rate(self.t)
            self._rate_crossing(v,v.m2_rate,self._threshold(v))
            return
        v.m2_rate = rate
        threshold, reason = self._threshold_context(v)
        self._rate_crossing(v,rate,threshold)
        decision = md.decide(v.detector, rate, threshold, self.t, cfg)
        if decision.action == md.ACTION_INSTALL_METER:
            v.m2_stage, v.high_since = 'METER', self.t
            v.meter_expires = self.t + cfg.meter_hard_timeout
            v.m2_counter, v.m2_sample, v.m2_next_poll = 0, None, self.t + 1.0
            self._event('M2 · DETECTION', f'{v.id}: {rate:.1f} pps >= {threshold}; '
                        f'{self.config["m2_meter_kbps"]} kbps meter; {reason}', 'warning')
        elif decision.action == md.ACTION_INSTALL_BLOCK:
            v.m2_stage = 'BLOCK'
            v.blocked_until = self.t + cfg.stage2_block_seconds
            v.meter_buckets.pop(('m2', 'm2'), None)
            self.totals['m2_blocks'] += 1
            self._event('M2 · STAGE 2', f'{v.id}: persistent rate after dwell; '
                        f'DROP for {cfg.stage2_block_seconds}s', 'danger')

    def _rate_crossing(self,v,rate,threshold):
        above=rate>=threshold
        if above!=v.rate_above and (above or v.rate_above is not None):
            self._event('M2 · RATE',f'{v.id}: {rate:.2f} pps {">=" if above else "<"} {threshold} pps threshold',
                        'warning' if above else 'info',vehicle=v.id,details={'rate_pps':rate,'threshold_pps':threshold,'above':above})
        v.rate_above=above

    def _m2_matches(self, source, dst, traffic):
        return bool(source and source.rsu and traffic in ('UDP_FLOOD', 'TELEMETRY')
                    and dst == self.victim
                    and self.config['m2_monitored_rsu'] in ('*', source.rsu))

    @staticmethod
    def _rule_matches(rule: dict, source: str, traffic: str, rsu: str | None) -> bool:
        return (rule["enabled"] and rule["source"] in ("*", source) and
                rule["traffic"] in ("*", traffic) and rule["rsu"] in ("*", rsu))

    def _matching_static_rule(self, source: str, traffic: str, rsu: str | None, packet=None) -> dict | None:
        if not self.config["m1_enabled"]: return None
        packet = packet or packet_for(source,self.victim,traffic,1024,rsu)
        for rule in sorted(self.rules, key=lambda r: (-r["priority"], r["id"])):
            if matches(rule,packet): return rule
        return None

    def _installed_decision(self, source, traffic, monitored, static, *, static_disabled):
        """Project live simulator state into the portable policy evaluator."""
        meters = []
        block_id = block_deadline = None
        if static and static['action'] == 'METER':
            meters.append(Meter(static['id'], 'm1', static['rate_kbps']))
        if monitored and self.config['m2_enabled']:
            if source.m2_stage == 'METER' and self.t < source.meter_expires:
                meters.append(Meter('m2-meter:' + source.id, 'm2',
                                    self.config['m2_meter_kbps'], source.meter_expires))
            if self.t < source.blocked_until:
                block_id, block_deadline = 'm2-block:' + source.id, source.blocked_until
        if source and self.config['m3_enabled'] and traffic != 'SAFETY':
            rate, _ = self._m3_policy(source)
            if rate:
                meters.append(Meter('m3-meter:' + source.id, 'm3', rate))
        return decide(static, tuple(meters), block_id, block_deadline,
                      safety=traffic == 'SAFETY', static_disabled=static_disabled)

    def _policy_plan(self, packet):
        """Read-only API projection of installed state."""
        matching = [r for r in sorted(self.rules, key=lambda r: (-r['priority'], r['id'])) if matches(r, packet)]
        static = matching[0] if matching and self.config['m1_enabled'] else None
        source = self.vehicles.get(packet['source'])
        monitored = packet['protocol'] == 'UDP' and self._m2_matches(source, packet['destination'], packet['traffic'])
        decision = self._installed_decision(source, packet['traffic'], monitored, static,
                                            static_disabled=bool(matching and not static))
        return dict(scope='installed-policy preview; no packet observation or token debit',packet=dict(packet),
                    matching_rules=[r['id'] for r in matching],selected_static_rule=static['id'] if static else None,
                    static_gate_enabled=self.config['m1_enabled'],action=decision.action,
                    deciding_rule=decision.rule_id,reason=decision.reason,
                    meter_rate_kbps=decision.rate_kbps if decision.action!='DROP' else None,
                    meters=[dict(id=m.rule_id,owner=m.owner,rate_kbps=m.rate_kbps) for m in decision.meters],
                    precedence=PRECEDENCE)

    def preview_packet(self,data):
        with self.lock:
            return deepcopy(self._policy_plan(validate_packet(data,self.vehicles)))

    def analyze_rule(self,data):
        with self.lock:
            identity=data.get('id') or f'rule-{self.next_rule}'
            if not isinstance(identity,str):raise ValueError('Rule ID must be a string')
            if data.get('id') and not any(r['id']==identity for r in self.rules):raise ValueError('Rule not found')
            rule=validate_rule(data,identity)
            proposed=[r for r in self.rules if r['id']!=identity]+[rule]
            return {'rule':rule,'warnings':analyze_rules(proposed,focus=identity),
                    'scope':'read-only draft analysis; no rule was installed'}

    def _hit_flow(self,rule_id,rate=None):
        stats=self.flow_stats.setdefault(rule_id,{'match_count':0,'last_matched':None,'since':self.t})
        stats['match_count']+=1
        stats['last_matched']=round(self.t,6)
        if rate is not None:stats['last_meter_rate_kbps']=rate

    def flow_table(self):
        """Bounded logical rules; numbers are simulated pipeline-local priorities."""
        rows=[]
        def row(key,origin,priority,action,active,temporary,**fields):
            stats=self.flow_stats.get(key,{})
            rows.append(dict(id=key,origin=origin,priority=priority,action=action,active=active,
                temporary=temporary,match_count=stats.get('match_count',0),last_matched=stats.get('last_matched'),
                counter_since=stats.get('since'),**fields))
        for r in sorted(self.rules,key=lambda r:(-r['priority'],r['id'])):
            row(r['id'],'M1' if r['id']=='rule-example' else 'User',r['priority'],r['action'],
                r['enabled'] and self.config['m1_enabled'],False,
                **{k:r.get(k) for k in ('source','destination','source_ip','destination_ip','protocol','src_port','dst_port','traffic','rsu','rate_kbps')})
        for v in self.vehicles.values():
            rate,_=self._m3_policy(v)
            for key,origin,priority,action,active,cap,expiry in (
                ('m2-meter:','M2',60,'METER',self.config['m2_enabled'] and v.m2_stage=='METER' and self.t<v.meter_expires,self.config['m2_meter_kbps'],v.meter_expires),
                ('m2-block:','M2',70,'DROP',self.config['m2_enabled'] and self.t<v.blocked_until,None,v.blocked_until),
                ('m3-meter:','M3',50,'METER',self.config['m3_enabled'] and rate is not None,rate,None)):
                identity=key+v.id
                if active or identity in self.flow_stats:
                    row(identity,origin,priority,action,bool(active),True,source=v.id,source_ip=NODE_IPS[v.id],
                        destination=self.victim if origin=='M2' else '*',destination_ip=NODE_IPS[self.victim] if origin=='M2' else '*',
                        protocol='UDP' if origin=='M2' else '*',src_port=None,dst_port=None,
                        traffic='victim UDP data' if origin=='M2' else 'non-safety data',rsu=self.config['m2_monitored_rsu'] if origin=='M2' else '*',
                        rate_kbps=cap if active else self.flow_stats.get(identity,{}).get('last_meter_rate_kbps'),expires_at=expiry)
        for key,traffic,port in (('system-safety','SAFETY',5005),('system-forward','*',None)):
            row(key,'System',0,'ALLOW',True,False,source='*',destination='*',source_ip='*',destination_ip='*',
                protocol='UDP',src_port=None,dst_port=port,traffic=traffic,rsu='*',rate_kbps=None)
        return rows

    def _route(self, src: str, dst: str) -> tuple[list[dict], str | None]:
        source = self.vehicles.get(src) or next((r for r in self.rsus if r["id"] == src), None)
        target = self.vehicles.get(dst) or next((r for r in self.rsus if r["id"] == dst), None)
        if not source or not target: return [], None
        if any(isinstance(node, Vehicle) and not node.mobility_active for node in (source, target)):
            return [], None
        a, b = vars(source) if isinstance(source, Vehicle) else source, vars(target) if isinstance(target, Vehicle) else target
        if isinstance(source, Vehicle) and isinstance(target, Vehicle):
            if dist(a, b) <= self.config["radio_range"]:
                return [dict(x=a["x"], y=a["y"]), dict(x=b["x"], y=b["y"])], "V2V"
            if source.rsu and target.rsu:
                r1 = next(r for r in self.rsus if r["id"] == source.rsu)
                r2 = next(r for r in self.rsus if r["id"] == target.rsu)
                route = [dict(x=a["x"], y=a["y"]), dict(x=r1["x"], y=r1["y"])]
                if r1["id"] != r2["id"]: route.append(dict(x=r2["x"], y=r2["y"]))
                route.append(dict(x=b["x"], y=b["y"]))
                return route, "V2I"
        elif isinstance(source, Vehicle) and source.rsu == dst:
            return [dict(x=a["x"], y=a["y"]), dict(x=b["x"], y=b["y"])], "V2I"
        elif not isinstance(source, Vehicle) and isinstance(target, Vehicle) and target.rsu == src:
            return [dict(x=a["x"], y=a["y"]), dict(x=b["x"], y=b["y"])], "I2V"
        return [], None

    def _record_packet(self, src: str, dst: str, traffic: str, size: int, delivered: bool,
                       reason: str, route: list[dict], link: str | None, meter: int | None):
        self.totals["sent"] += 1
        self.totals["delivered" if delivered else "dropped"] += 1
        self.totals["delivered_bytes" if delivered else "dropped_bytes"] += size
        self.reasons[reason] += 1
        malicious = traffic == "UDP_FLOOD"
        self.outcomes.append((self.t, delivered, malicious))
        self.totals["attack_sent" if malicious else "legitimate_sent"] += 1
        if delivered:
            self.totals["attack_delivered" if malicious else "legitimate_delivered"] += 1
        if src in self.vehicles:
            v = self.vehicles[src]
            v.messages['sent_' + traffic] += 1
            v.sent += 1
            if delivered: v.delivered += 1
            else: v.dropped += 1
        if delivered and dst in self.vehicles:
            self.vehicles[dst].received += 1
            self.vehicles[dst].messages['received_' + traffic] += 1
        for rsu in self.rsus:
            if any(p['x'] == rsu['x'] and p['y'] == rsu['y'] for p in route):
                counters = self.rsu_stats[rsu['id']]
                counters['path_attempts'] += 1
                counters['path_delivered' if delivered else 'path_dropped'] += 1
                if delivered: counters['delivered_bytes'] += size
        visual_chance = 0.45 if traffic != "UDP_FLOOD" else .028
        if traffic != APPLICATION_TRAFFIC and route and self.visual_rng.random() < visual_chance:
            self.pulses.append({"id": f"{self.tick_index}-{self.totals['sent']}", "t": round(self.t, 3),
                                "src": src, "dst": dst, "traffic": traffic, "ok": delivered,
                                "link": link, "reason": reason, "route": route, "meter": meter})

    def _send(self, src: str, dst: str, traffic: str, size: int, *, radio_rng=None):
        # Draw once per offered packet so defenses cannot change the future
        # channel-loss sequence in matched seeded simulation comparisons.
        application = traffic == APPLICATION_TRAFFIC
        rng = radio_rng or (self.application_ingress.radio_rng if application else self.rng)
        radio_lost = rng.random() < self.config["loss_probability"]
        source = self.vehicles.get(src)
        path, link = self._route(src, dst)
        source_rsu = source.rsu if source else src
        packet = packet_for(src,dst,traffic,size,source_rsu,
                            destination_port=APPLICATION_PORT if application else None)
        first_match = next((rule for rule in sorted(self.rules, key=lambda r: (-r['priority'], r['id']))
                            if matches(rule, packet)), None)
        rule = first_match if self.config['m1_enabled'] else None
        monitored = self._m2_matches(source, dst, traffic)
        if monitored and not (rule and rule['action'] == 'DROP'):
            self._detect_attack(source, observe=True)
        decision = self._installed_decision(source, traffic, monitored, rule,
                                            static_disabled=bool(first_match and not rule))
        executed=[]
        if rule:
            self._hit_flow(rule['id'],rule.get('rate_kbps'));executed.append(rule['id'])
        drop_reason = None
        determining_rule=decision.rule_id
        if decision.action=='DROP':
            drop_reason='M1_STATIC_DROP' if rule and rule['action']=='DROP' else 'M2_TEMP_BLOCK'
            if drop_reason=='M2_TEMP_BLOCK':
                self._hit_flow(determining_rule);executed.append(determining_rule)
        meter = decision.rate_kbps
        if not path and not drop_reason: drop_reason = "NO_ROUTE"
        if drop_reason is None and meter:
            for entry in decision.meters:
                if entry.rule_id not in executed:
                    self._hit_flow(entry.rule_id, entry.rate_kbps)
                    executed.append(entry.rule_id)
            # Keep independent policy budgets: an unrelated unmetered packet
            # must not reset a flood meter or replenish a shared M3 source cap.
            budgets = []
            meter_buckets = source.meter_buckets if source else self.rsu_meter_buckets[src]
            for entry in decision.meters:
                rate, owner = entry.rate_kbps, entry.owner
                scope = (owner, rule["id"] if owner == "m1" else owner)
                capacity = max(2048, rate * 125 * .25)
                bucket = meter_buckets.get(scope)
                if bucket is None:
                    bucket = {"tokens": capacity, "rate": rate, "at": self.t}
                    meter_buckets[scope] = bucket
                else:
                    bucket["tokens"] = min(capacity, bucket["tokens"] +
                        bucket["rate"] * 125 * max(0, self.t - bucket["at"]))
                    bucket["rate"], bucket["at"] = rate, self.t
                budgets.append((bucket, owner))
            exhausted = [(bucket, owner) for bucket, owner in budgets
                         if bucket["tokens"] + 1e-9 < size]
            if exhausted:
                drop_reason = "RATE_LIMIT"
                self.totals[f"{exhausted[0][1]}_meter_drops"] += 1
                determining_rule=next(m.rule_id for m in decision.meters if m.owner==exhausted[0][1])
            else:
                for bucket, owner in budgets:
                    bucket["tokens"] -= size
        if drop_reason is None:
            system='system-safety' if traffic=='SAFETY' else 'system-forward'
            self._hit_flow(system);executed.append(system)
        if drop_reason is None and radio_lost:
            drop_reason = "RADIO_LOSS"
        if drop_reason is None and link in ("V2I", "I2V"):
            gateway = source.rsu if source else src
            if gateway in self.rsu_tokens:
                if self.rsu_tokens[gateway] < size:
                    drop_reason = "RSU_CONGESTION"
                else:
                    self.rsu_tokens[gateway] -= size
        self._record_packet(src, dst, traffic, size, drop_reason is None, drop_reason or "FORWARDED",
                            path, link, meter)
        if self.traffic_features is not None:
            self.traffic_features.observe_packet(self.t, self.totals['sent'], packet, link,
                                                 drop_reason is None)
        if self.traffic_preprocessing is not None and drop_reason == 'M1_STATIC_DROP':
            self.traffic_preprocessing.flag(self.t, src)
        self.last_decisions[src]=dict(scope='actual simulated packet',sequence=self.totals['sent'],time=round(self.t,6),
            packet=packet,policy_action=decision.action,deciding_rule=determining_rule,
            reason=f'{determining_rule}: independent token budget exhausted.' if drop_reason=='RATE_LIMIT' else decision.reason,
            outcome=drop_reason or 'FORWARDED',received=drop_reason is None,
            matched_rules=executed,meter_rate_kbps=meter if decision.action!='DROP' else None)
        return drop_reason is None

    def _tick_vehicle(self, v: Vehicle, dt: float):
        if not v.mobility_active: return
        v.safety_acc += dt * 2
        v.data_acc += dt * 1.3
        safety_events = min(int(v.safety_acc), 10)
        data_events = min(int(v.data_acc), 10)
        v.safety_acc -= safety_events
        v.data_acc -= data_events
        is_bad = v.id == self.attacker and self.scenario in ("misinformation", "combined")
        for sample_i in range(safety_events):
            sample_at = self.t - min(dt * .75, (safety_events - 1 - sample_i) * .5)
            self._send_safety(v, is_bad, sample_at)
        for _ in range(data_events):
            if v.rsu: self._send(v.id, v.rsu, "TELEMETRY", 420)
        if v.id == self.attacker and self.scenario in ("flood", "combined"):
            v.flood_acc += self.config["flood_pps"] * dt
            count = min(int(v.flood_acc), 200)
            v.flood_acc -= count
            for _ in range(count): self._send(v.id, self.victim, "UDP_FLOOD", 1024)

    def step(self, dt: float = .1):
        with self.lock:
            if not self.running: return
            if not math.isfinite(dt) or dt <= 0:
                raise ValueError("Step duration must be positive and finite")
            remaining = min(dt, .25) * self.speed_factor
            while remaining > 1e-9:
                substep = min(.1, remaining)
                if self._step(substep) is False:
                    break
                remaining -= substep
            live = self.live_verification
            batch = live.prepare(LiveRuntime(self)) if live is not None and self.running else None
        if batch is not None:
            try:
                assessments = tuple(assess_claim(job.claim, job.matches, batch.now, method=live.settings.method,
                                                 settings=live.settings.assessment, trust=job.trust, lineage=job.lineage)
                                    for job in batch.jobs)
                with self.lock:
                    if self.live_verification is live:
                        if self.running:
                            live.commit(batch, assessments, LiveRuntime(self))
                        else:
                            live.discard(batch)
            finally:
                with self.lock:
                    live.busy = False
        stage5 = self.stage5
        if stage5 is not None:
            with self.lock:
                if self.stage5 is not stage5 or not self.running:
                    return
                if self.live_verification is not None:
                    stage5.collect_outcomes(self.live_verification.recent_outcomes())
                stage5.advance_models(self.t)

    def _step(self, dt):
        with self.lock:
            self.t += dt
            self.tick_index += 1
            try:
                self._move(dt)
            except ConnectionError as exc:
                if self.mobility_mode != 'sumo':
                    raise
                # No packet or defense work has run for this tick. Keep the
                # current run intact and require an explicit reconnect/fallback.
                self.t -= dt
                self.tick_index -= 1
                self.running = False
                if self.live_verification is not None:
                    self.live_verification.interrupt()
                bridge, self.sumo_bridge = self.sumo_bridge, None
                if bridge:
                    bridge.close()
                self._event('MOBILITY', f'SUMO connection lost; simulation paused: {exc}', 'warning')
                return False
            if self.doubt_observer is not None:
                self._sync_doubt_presence()
            self._sync_application_presence()
            if self.stage5 is not None:
                self.stage5.presence(self, dt)
            self._collect_traffic_motion()
            if not self.config["m2_enabled"]:
                self._prune_handover_window(self.t - self.m2_config.handover_window_seconds)
            for v in self.vehicles.values():
                while v.tx_times and v.tx_times[0] < self.t - self.config['m2_window_sec']:
                    v.tx_times.popleft()
                self._detect_attack(v)
            for r in self.rsus:
                rid = r["id"]
                capacity = self.config["rsu_backhaul_mbps"] * 125000
                self.rsu_tokens[rid] = min(capacity * .25, self.rsu_tokens[rid] + capacity * dt)
            for v in self.vehicles.values():
                self._tick_vehicle(v, dt)
            # Simulated infrastructure-to-vehicle beacons, approximately 1 Hz.
            if int((self.t - dt)) < int(self.t):
                for r in self.rsus:
                    attached = [v for v in self.vehicles.values() if v.rsu == r["id"]]
                    if attached:
                        self._send(r["id"], attached[0].id, "BEACON", 100)
            if self.traffic_features is not None:
                for v in self.vehicles.values():
                    eligible = (self.config['m2_enabled'] and v.rsu
                                and self.config['m2_monitored_rsu'] in ('*', v.rsu)
                                and v.m2_stage != 'BLOCK')
                    self.traffic_features.observe_elevation(self.t, v.id,
                                                            v.rate_above if eligible else None)
            sampled = False
            if self.traffic_preprocessing is not None:
                unsafe = {v.id for v in self.vehicles.values()
                          if (v.m2_stage != 'NORMAL' or v.rate_above is not False or not v.rsu
                              or self.config['m2_monitored_rsu'] not in ('*', v.rsu))}
                sampled = self.traffic_preprocessing.tick(
                    self.t, self.traffic_features, unsafe_sources=unsafe,
                    defenses_available=all(self.config[name] for name in ('m1_enabled', 'm2_enabled', 'm3_enabled')),
                )
                if self.traffic_evidence is not None:
                    self.traffic_evidence.tick(
                        self.traffic_features, self.traffic_preprocessing, self.vehicles,
                        sampled=sampled, m2_enabled=self.config['m2_enabled'],
                    )
            if self.doubt_observer is not None:
                if self.doubt_observer.due(self.t) or (sampled and self.traffic_evidence is not None):
                    for vehicle in self.vehicles.values():
                        if vehicle.mobility_active:
                            result = self._evaluate_doubt(vehicle, publish=True)
                            if self.stage5 is not None:
                                self.stage5.ingest_doubt(result, self.t+self.doubt_observer.settings.evaluation_interval)
                    if self.verification_scheduler is not None:
                        self.verification_scheduler.observe(self.t, self._verification_results())
            self._history_acc += dt
            if self._history_acc >= 1.0:
                self._history_acc -= 1
                self._snapshot_history()

    def _window(self, interval: float = 10.0) -> tuple[int, int, int, int]:
        cutoff = self.t - interval
        while self.outcomes and self.outcomes[0][0] < cutoff:
            self.outcomes.popleft()
        sent = len(self.outcomes)
        delivered = sum(bool(x[1]) for x in self.outcomes)
        legitimate = [x for x in self.outcomes if not x[2]]
        legit_ok = sum(bool(x[1]) for x in legitimate)
        return sent, delivered, len(legitimate), legit_ok

    def _snapshot_history(self):
        sent, delivered, leg_total, leg_ok = self._window()
        self.history.append({"t": round(self.t), "pps": round(sent / min(10.0, max(self.t, 1))),
                             "delivered": round(delivered / min(10.0, max(self.t, 1))),
                             "dropped": round((sent - delivered) / min(10.0, max(self.t, 1))),
                             "legit_pdr": round(100 * leg_ok / leg_total, 1) if leg_total else 100})

    def status(self) -> dict:
        with self.lock:
            sent, delivered, legit_total, legit_ok = self._window()
            all_sent = self.totals["sent"]
            all_delivered = self.totals["delivered"]
            active = sum((self.config["m2_enabled"] and v.m2_stage in ("METER", "BLOCK")) or
                         (self.config["m3_enabled"] and self._m3_policy(v)[0] is not None)
                         for v in self.vehicles.values())
            runtime_policies = []
            for v in self.vehicles.values():
                static = self._matching_static_rule(v.id, "UDP_FLOOD", v.rsu)
                rate, trust_state = self._m3_policy(v)
                m2_state = v.m2_stage if self.config["m2_enabled"] else "DISABLED"
                monitored = self._m2_matches(v, self.victim, 'UDP_FLOOD')
                caps = ([static["rate_kbps"]] if static and static["action"] == "METER" else [])
                if monitored and m2_state == "METER": caps.append(self.config["m2_meter_kbps"])
                if rate and self.config["m3_enabled"]: caps.append(rate)
                effective_drop = bool(static and static["action"] == "DROP") or (monitored and m2_state == "BLOCK")
                if static or m2_state in ("METER", "BLOCK") or (rate and self.config["m3_enabled"]):
                    runtime_policies.append({"vehicle": v.id, "rsu": v.rsu,
                                             "static_action": static["action"] if static else None,
                                             "static_rule_id": static["id"] if static else None,
                                             "m2_state": m2_state,
                                             "m3_state": trust_state if self.config["m3_enabled"] else "DISABLED",
                                             "m3_meter_kbps": rate if self.config["m3_enabled"] else None,
                                             "effective_udp_action": "DROP" if effective_drop else "METER" if caps else "ALLOW",
                                             "effective_udp_destination": self.victim,
                                             "effective_udp_meter_kbps": None if effective_drop or not caps else min(caps)})
            now = self.t
            return {
                "time": round(now, 2), "running": self.running, "speed_factor": self.speed_factor,
                "scenario": self.scenario, "attacker": self.attacker, "victim": self.victim,
                "mobility_mode": self.mobility_mode,
                "mobility_model": self.mobility_model,
                "vehicles": [self._vehicle_snapshot(v, now) for v in self.vehicles.values()],
                "rsus": [dict(r, vehicles=sum(1 for v in self.vehicles.values() if v.rsu == r["id"]),
                              associated_vehicles=[v.id for v in self.vehicles.values() if v.rsu == r['id']],
                              traffic=dict(self.rsu_stats[r['id']])) for r in self.rsus],
                "pulses": [p for p in self.pulses if now - p["t"] <= 3],
                "runtime_policies": runtime_policies,
                "flow_table": self.flow_table(), "rule_warnings": analyze_rules(self.rules),
                "decision_inspector": {v.id:{'preview':self._policy_plan(packet_for(v.id,self.victim,'UDP_FLOOD',1024,v.rsu)),
                    'last_packet':deepcopy(self.last_decisions.get(v.id))} for v in self.vehicles.values()},
                "controller_events": list(self.events),
                "packet_schema": {"node_ips":dict(NODE_IPS),"protocol":"UDP","destination_ports":dict(PORTS)},
                "events": list(self.events)[:65], "rules": deepcopy(self.rules), "config": deepcopy(self.config),
                "history": list(self.history)[-60:],
                **({"trust_duplicates": self.totals['duplicate_safety']}
                   if self.config.get('trust_mode') == 'adaptive' else {}),
                "reasons": dict(self.reasons),
                "stats": {"sent": all_sent, "delivered": all_delivered,
                          "dropped": all_sent - all_delivered,
                          "pdr": round(100 * all_delivered / all_sent, 1) if all_sent else 100,
                          "legit_pdr": round(100 * legit_ok / legit_total, 1) if legit_total else 100,
                          "pps": round(sent / min(10.0, max(now, 1))),
                          "recent_drops": sent - delivered, "handovers": self.totals["handovers"],
                          "invalid_safety": self.totals["invalid_safety"],
                          "observed_safety": self.totals['observed_safety'],
                          "rejected_safety": self.totals['rejected_safety'],
                          "m2_blocks": self.totals["m2_blocks"],
                          "enforced_vehicles": active,
                          "rate_limited": self.reasons["RATE_LIMIT"],
                          "m1_meter_drops": self.totals["m1_meter_drops"],
                          "m2_meter_drops": self.totals["m2_meter_drops"],
                          "m3_meter_drops": self.totals["m3_meter_drops"],
                          "m1_dropped": self.reasons["M1_STATIC_DROP"],
                          "m2_dropped": self.reasons["M2_TEMP_BLOCK"],
                          "attack_sent": self.totals["attack_sent"],
                          "attack_delivered": self.totals["attack_delivered"],
                          "legitimate_sent": self.totals["legitimate_sent"],
                          "legitimate_delivered": self.totals["legitimate_delivered"]},
                "note": "Discrete-event SDN/VANET simulation; no physical radios, Ryu or OVS are running.",
            }

    def _vehicle_snapshot(self, v, now):
        threshold, _ = self._threshold_context(v, prune=False)
        snapshot = v.snapshot(now, threshold, self.config['m3_enabled'])
        if self.config.get('trust_mode') == 'adaptive':
            trust = self._trust_snapshot(v)
            rate, state = self._m3_policy(v) if self.config['m3_enabled'] else (None, 'DISABLED')
            snapshot.update(reputation=round(trust['reputation'], 3) if trust['reputation'] is not None else None,
                            m3_kbps=rate, m3_state=state, adaptive_trust=trust,
                            last_safety_valid=trust['latest']['consistent'] if trust['latest'] else None,
                            last_invalid_reason=trust['latest']['reason'] if trust['latest']
                            and not trust['latest']['consistent'] else '')
        return snapshot

    def set_scenario(self, scenario: str, attacker: str | None = None, victim: str | None = None):
        with self.lock:
            if scenario not in ("normal", "flood", "misinformation", "combined"):
                raise ValueError("Scenario must be normal, flood, misinformation or combined")
            new_attacker = self.attacker if attacker is None else attacker
            new_victim = self.victim if victim is None else victim
            if not isinstance(new_attacker, str) or new_attacker not in self.vehicles:
                raise ValueError("Unknown attacker vehicle")
            if not isinstance(new_victim, str) or new_victim not in self.vehicles:
                raise ValueError("Unknown victim vehicle")
            if new_attacker == new_victim: raise ValueError("Attacker and victim must differ")
            self.attacker, self.victim = new_attacker, new_victim
            self.scenario = scenario
            self._event("SCENARIO", {
                "normal": "Normal traffic restored; outstanding dynamic policies recover by policy",
                "flood": f"UDP flood started: {self.attacker} → {self.victim}",
                "misinformation": f"False safety reports started: {self.attacker}",
                "combined": f"Combined UDP flood + false safety reports: {self.attacker}",
            }[scenario], "danger" if scenario != "normal" else "success",vehicle=self.attacker,
                details={'scenario':scenario,'attacker':self.attacker,'victim':self.victim})
            return self.status()

    def set_running(self, running: bool):
        with self.lock:
            if self.live_verification is not None and self.running != bool(running):
                self.live_verification.interrupt()
            self.running = bool(running)
            self._event("SYSTEM", "Simulation resumed" if running else "Simulation paused")
            return self.status()

    def set_speed(self, factor: float):
        with self.lock:
            if factor not in (0.5, 1, 2, 4): raise ValueError("Speed must be 0.5, 1, 2, or 4")
            self.speed_factor = factor
            return self.status()

    def reset(self):
        with self.lock:
            cfg, rules, next_rule = deepcopy(self.config), deepcopy(self.rules), self.next_rule
            old_mode = self.mobility_mode
            if self.sumo_bridge: self.sumo_bridge.close()
            fresh = self._fresh_run()
            fresh.set_config(cfg)
            fresh._associate(initial=True)
            fresh.rsu_tokens = {r["id"]: cfg["rsu_backhaul_mbps"] * 125000 * .25
                                for r in fresh.rsus}
            for attr in ("running", "speed_factor", "t", "tick_index", "scenario", "attacker",
                         "victim", "vehicles", "rsus", "rsu_tokens", "events", "pulses", "history",
                         "outcomes", "totals", "reasons", "_history_acc", "rng", "visual_rng",
                         "rsu_meter_buckets", "rsu_stats", "handover_times", "m2_config",
                         "event_sequence", "flow_stats", "last_decisions",
                         "junction_claims", "merge_claims", "mobility_waits", "traffic_features",
                         "traffic_preprocessing"):
                setattr(self, attr, getattr(fresh, attr))
            self._reset_traffic_evidence(fresh)
            self.config, self.rules, self.next_rule = cfg, rules, next_rule
            self.mobility_mode, self.sumo_bridge = "builtin", None
            self._begin_observation_run()
            if old_mode == "sumo":
                # Retain safe fallback if SUMO is unavailable on restart.
                try: self.set_mobility_mode("sumo")
                except ValueError: self._event("MOBILITY", "SUMO restart failed; using built-in trajectories", "warning")
            return self.status()

    def set_mobility_mode(self, mode: str):
        with self.lock:
            if mode not in ("builtin", "sumo"):
                raise ValueError("Mode must be builtin or sumo")
            if mode == 'sumo' and self.mobility_mode == 'sumo' and self.sumo_bridge is None:
                from backend.mobility.sumo import SumoBridge
                provider = SumoBridge(seed=self.seed)
                try:
                    provider.start()
                    if self.t > 0:
                        provider.step(self.t)  # Replay seeded mobility to the paused clock.
                    self.sumo_bridge = provider
                    self._move(0)
                except Exception as exc:
                    self.sumo_bridge = None
                    provider.close()
                    raise ValueError(f'SUMO reconnect failed: {exc}') from None
                if self.doubt_observer is not None:
                    self._sync_doubt_presence()
                    self.doubt_observer.reconnect(self.t)
                self._sync_application_presence()
                if self.stage5 is not None:
                    self.stage5.presence(self, 0.)
                    self.stage5.reset_checks(self.t)
                if self.live_verification is not None:
                    self.live_verification.interrupt()
                if self.verification_scheduler is not None:
                    self.verification_scheduler.reconcile(self.t, self._verification_results())
                self._event('MOBILITY', 'SUMO reconnected at paused simulation time', 'success')
                return self.status()
            if self.mobility_mode == mode: return self.status()
            provider = None
            if mode == "sumo":
                from backend.mobility.sumo import SumoBridge
                provider = SumoBridge(seed=self.seed)
                provider.start()  # Validates native SUMO/TraCI before modifying state.
            if self.sumo_bridge: self.sumo_bridge.close()
            # Reset counters on mobility-engine changes: mixing runs is misleading.
            cfg, rules, next_rule = deepcopy(self.config), deepcopy(self.rules), self.next_rule
            fresh = self._fresh_run()
            fresh.set_config(cfg)
            fresh._associate(initial=True)
            fresh.rsu_tokens = {r["id"]: cfg["rsu_backhaul_mbps"] * 125000 * .25
                                for r in fresh.rsus}
            for attr in ("running", "speed_factor", "t", "tick_index", "scenario", "attacker",
                         "victim", "vehicles", "rsus", "rsu_tokens", "events", "pulses", "history",
                         "outcomes", "totals", "reasons", "_history_acc", "rng", "visual_rng",
                         "rsu_meter_buckets", "rsu_stats", "handover_times", "m2_config",
                         "event_sequence", "flow_stats", "last_decisions",
                         "junction_claims", "merge_claims", "mobility_waits", "traffic_features",
                         "traffic_preprocessing"):
                setattr(self, attr, getattr(fresh, attr))
            self._reset_traffic_evidence(fresh)
            self.config, self.rules, self.next_rule = cfg, rules, next_rule
            self.mobility_mode, self.sumo_bridge = mode, provider
            if provider:
                for v in self.vehicles.values():
                    v.mobility_active, v.speed, v.movement = False, 0, 'awaiting SUMO departure'
                    v.adaptive_trust = None
                    v.rsu, v.last_rsu, v.disconnected_at = None, None, None
                self._associate(initial=True)
                self._collect_traffic_motion()
                self._record_motion()
            self._begin_observation_run()
            self._event("MOBILITY", "Native SUMO TraCI mobility enabled; experiment reset" if mode == "sumo"
                        else "Built-in road mobility enabled; experiment reset", "success")
            return self.status()

    def set_config(self, changes: dict):
        with self.lock:
            allowed = {
                "base_pps": (int, 20, 800), "flood_pps": (int, 50, 800),
                "stage2_after_sec": (float, 1, 30), "block_duration_sec": (float, 1, 120),
                "m2_meter_kbps": (int, 50, 10000), "radio_range": (int, 50, 350),
                "m2_window_sec": (float, 1, 30), "m2_meter_lifetime_sec": (float, 2, 120),
                "m2_reset_sec": (float, 1, 120), "dense_pps": (int, 20, 800),
                "sparse_pps": (int, 20, 800), "handover_floor_pps": (int, 20, 800),
                "rsu_range": (int, 130, 500), "rsu_backhaul_mbps": (float, .25, 50),
                "max_reported_speed_kmh": (int, 40, 300),
                "max_acceleration_mps2": (float, .1, 50), "position_tolerance_m": (float, 0, 100),
                "reputation_penalty": (float, .01, .5), "recovery_every": (int, 1, 50),
                "recovery_gain": (float, .005, .2), "loss_probability": (float, 0, .3),
            }
            validated = {}
            for name, value in changes.items():
                if name in ("m1_enabled", "m2_enabled", "m3_enabled"):
                    if not isinstance(value, bool): raise ValueError(f"{name} requires true/false")
                elif name == 'm2_monitored_rsu':
                    if value not in ('*', 'RSU-1', 'RSU-2', 'RSU-3'):
                        raise ValueError('m2_monitored_rsu must be * or an RSU ID')
                elif name == 'trust_mode':
                    if value not in ('legacy', 'adaptive'):
                        raise ValueError('trust_mode must be legacy or adaptive')
                elif name == 'trust_recovery_seconds':
                    value = bounded(name, value, .5, 120)
                elif name == 'trust_recovery_rate':
                    value = bounded(name, value, .001, .25)
                elif name == 'trust_confidence_gain':
                    value = bounded(name, value, 0, 1)
                else:
                    if name not in allowed: raise ValueError(f"Unknown configuration: {name}")
                    typ, lo, hi = allowed[name]
                    if not isinstance(value, (int, float)) or isinstance(value, bool) or not lo <= value <= hi:
                        raise ValueError(f"{name} must be between {lo} and {hi}")
                    value = typ(value)
                validated[name] = value
            proposed = dict(self.config, **validated)
            if proposed['m2_meter_lifetime_sec'] <= proposed['stage2_after_sec']:
                raise ValueError('M2 flow lifetime must exceed Stage 1 dwell')
            mode_changed = proposed.get('trust_mode', 'legacy') != self.config.get('trust_mode', 'legacy')
            recovery_changed = any(proposed.get(key) != self.config.get(key) for key in
                                   ('trust_recovery_seconds', 'trust_recovery_rate', 'm3_enabled'))
            physical_keys = ("m3_enabled", "max_reported_speed_kmh", "max_acceleration_mps2", "position_tolerance_m")
            physical_changed = mode_changed or any(proposed[key] != self.config[key] for key in physical_keys)
            if physical_changed and self.doubt_observer is not None:
                self.doubt_observer.clear_physical()
            if self.stage5 is not None and (physical_changed or recovery_changed):
                self.stage5.reset_checks(self.t, clear_evidence=physical_changed)
            self.config.update(validated)
            self.m2_config = detector_config(self.config)
            for v in self.vehicles.values():
                if not self.config["m2_enabled"]:
                    self._reset_m2(v, 'M2 disabled')
                if not self.config["m3_enabled"]:
                    v.meter_buckets.pop(("m3", "m3"), None)
                if mode_changed:
                    for key in tuple(v.meter_buckets):
                        if key[0] == 'm3':
                            del v.meter_buckets[key]
                    if self.config.get('trust_mode') == 'adaptive' and v.mobility_active:
                        self._initialize_trust(v, self.trust_catalog.lookup(v.x, v.y)[0])
                if v.adaptive_trust is not None and (mode_changed or recovery_changed):
                    v.adaptive_trust.clear_streak()
                    v.adaptive_trust.invalid_streak = 0
            for name, value in validated.items():
                self._event("POLICY", f"Controller setting {name} = {value}", "info")
            return self.status()

    @staticmethod
    def _validated_rule(data: dict, rule_id: str) -> dict:
        return validate_rule(data,rule_id)

    def upsert_rule(self, data: dict, rule_id: str | None = None):
        with self.lock:
            if rule_id is not None and not any(r["id"] == rule_id for r in self.rules):
                raise ValueError("Rule not found")
            if rule_id is None:
                if len(self.rules) >= 100: raise ValueError("100 rules maximum")
                rule_id = f"rule-{self.next_rule}"
                creating = True
            else:
                creating = False
            rule = self._validated_rule(data, rule_id)
            if creating: self.next_rule += 1
            self.rules = [r for r in self.rules if r["id"] != rule_id] + [rule]
            self.flow_stats.pop(rule_id,None)
            for buckets in [v.meter_buckets for v in self.vehicles.values()] + list(self.rsu_meter_buckets.values()):
                buckets.pop(('m1',rule_id),None)
            self._event("M1 · RULE", f"{'Enabled' if rule['enabled'] else 'Saved'} {rule_id}: {rule['label']} ({rule['action']}, source {rule['source']})", "warning",
                        vehicle=rule['source'] if rule['source'] in self.vehicles else None,origin='User',
                        details={'rule_id':rule_id,'operation':'install' if creating else 'update','enabled':rule['enabled']})
            return self.status()

    def delete_rule(self, rule_id: str):
        with self.lock:
            removed=next((r for r in self.rules if r['id']==rule_id),None)
            if removed is None:raise ValueError('Rule not found')
            self.rules = [r for r in self.rules if r["id"] != rule_id]
            self.flow_stats.pop(rule_id,None)
            for buckets in [v.meter_buckets for v in self.vehicles.values()] + list(self.rsu_meter_buckets.values()):
                buckets.pop(("m1", rule_id), None)
            self._event("M1 · RULE", f"Removed static rule {rule_id}", "info",origin='User',
                        vehicle=removed['source'] if removed['source'] in self.vehicles else None,
                        details={'rule_id':rule_id,'operation':'remove'})
            return self.status()

    def simulation_report(self) -> dict:
        with self.lock:
            return {"metadata": {"project": "MarsVanet Visual Unified", "mode": "simulation",
                                  "policy_implementation": ("adaptive_trust_v1_with_original_policy_helpers"
                                      if self.config.get('trust_mode') == 'adaptive'
                                      else "original_pure_python_helpers_v1"),
                                  "m2_scope": {"victim": self.victim,
                                               "ingress_rsu": self.config['m2_monitored_rsu'],
                                               "source_state": "per_vehicle_across_handover",
                                               "rate_evidence": "simulated ingress events and one-second counter deltas"},
                                  "m3_speed_unit": "m/s in safety payload; km/h in UI",
                                  "seed": self.seed, "attack_metric_scope": "UDP_FLOOD packets only",
                                  "time": round(self.t, 3), "scenario": self.scenario,
                                  "mobility_mode": self.mobility_mode, "mobility_model": self.mobility_model},
                    "config": deepcopy(self.config), "rules": deepcopy(self.rules),
                    **({"adaptive_trust": {
                        "catalog_as_of": self.trust_catalog.as_of,
                        "catalog": [dict(vars(p)) for p in self.trust_catalog.profiles],
                        "duplicate_safety": self.totals['duplicate_safety'],
                        "vehicles": {v.id: self._trust_snapshot(v) for v in self.vehicles.values()},
                    }} if self.config.get('trust_mode') == 'adaptive' else {}),
                    "flow_table": self.flow_table(), "last_packet_decisions": deepcopy(self.last_decisions),
                    "rule_warnings": analyze_rules(self.rules),
                    "summary": self.status()["stats"], "reasons": dict(self.reasons),
                    "history": list(self.history), "events": list(reversed(self.events))}
