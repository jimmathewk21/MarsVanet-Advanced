"""Bounded, read-only dashboard projection of the Stage 3 observer and queue."""
from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import blake2s

from backend.api.m2_traffic import DASHBOARD_SESSION, settings_flags as traffic_flags
from backend.security.doubt.models import DoubtResult, DoubtSettings
from backend.security.verification.models import SchedulerSnapshot, VerificationSettings


SCHEMA = "marsnet.doubt_verification.dashboard.v1"
PENDING_LIMIT = 12
HISTORY_LIMIT = 8
PHYSICAL_LIMIT = 4
DEFAULT_SCHEDULER = VerificationSettings()
OPTIONS = {"observer": DoubtSettings, "scheduler": VerificationSettings}
PARAMETERS = (
    "elevated_threshold", "elevated_observations", "low_doubt_threshold", "audit_probability",
    "audit_interval", "pending_capacity", "pending_per_vehicle", "budget_interval",
    "dispatch_budget", "dispatch_per_vehicle", "audit_budget", "candidate_lifetime",
)


def parse_settings(values, current):
    if (not isinstance(values, dict) or values.keys() != OPTIONS.keys()
            or any(type(value) is not bool for value in values.values())):
        raise ValueError("Expected true/false for observer and scheduler")
    if values["scheduler"] and not values["observer"]:
        raise ValueError("Verification scheduling requires the behavioral doubt observer")
    return tuple((prior or factory()) if values[key] else None
                 for (key, factory), prior in zip(OPTIONS.items(), current))


def settings_flags(settings):
    return {key: setting is not None for key, setting in zip(OPTIONS, settings)}


def settings_view(engine):
    active = settings_flags(engine.verification_settings())
    pending = engine.next_verification_settings
    return dict(active=active, next_run=settings_flags(pending) if pending is not None else active)


@dataclass(frozen=True, slots=True)
class DashboardCapture:
    metadata: dict
    doubt: DoubtResult | None
    queue: SchedulerSnapshot | None


def capture_dashboard(engine, vehicle_id):
    """Capture selected and pending-vehicle evidence while the caller holds the engine lock."""
    vehicle = engine.vehicles.get(vehicle_id)
    active = bool(vehicle and vehicle.mobility_active)
    doubt = engine.latest_doubt(vehicle_id)
    scheduler = engine.verification_scheduler
    settings = scheduler.settings if scheduler is not None else DEFAULT_SCHEDULER
    queue = budget = None
    if scheduler is not None:
        results = []
        for identifier in scheduler.pending_vehicle_ids():
            result = doubt if identifier == vehicle_id else engine.latest_doubt(identifier)
            if result is not None:
                results.append(result)
        queue = scheduler.snapshot(engine.t, tuple(results))
        budget = dict(
            interval_index=queue.budget_interval_index,
            global_used=queue.dispatches_in_interval,
            vehicle_used=(scheduler.vehicle_dispatches(vehicle_id, queue.budget_interval_index)
                          if vehicle is not None else None),
            audits_used=queue.audits_in_interval,
        )
    metadata = dict(
        schema=SCHEMA, session=DASHBOARD_SESSION, generation=engine.traffic_generation,
        time=engine.t, running=engine.running, vehicle=vehicle_id, active=active,
        settings=settings_view(engine),
        prerequisites=dict(m2=traffic_flags(engine.traffic_settings()), m3=engine.config["m3_enabled"]),
        parameters={key: getattr(settings, key) for key in PARAMETERS}, budget=budget,
    )
    return DashboardCapture(metadata, doubt, queue)


def _token(*items):
    return blake2s(repr(items).encode("utf-8"), digest_size=12).hexdigest()


def _physical_excerpt(observations):
    tail = observations[-PHYSICAL_LIMIT:]
    if len(observations) > PHYSICAL_LIMIT:
        strongest = max(observations, key=lambda item: (item.severity or 0, item.received_at))
        if strongest not in tail:
            return (strongest, *tail[1:])
    return tail


def _traffic_excerpt(sample):
    if sample is None:
        return None
    return dict(
        evidence_id=sample.evidence_id, evidence_schema=sample.evidence_schema,
        window_start=sample.window_start, window_end=sample.window_end,
        context=asdict(sample.context), quality=asdict(sample.quality), baseline=asdict(sample.baseline),
        features=[asdict(feature) for feature in sample.features
                  if feature.name in ("outgoing_pps", "outgoing_Bps")],
        reason_codes=sample.reason_codes,
    )


def dashboard_view(capture, known_doubt=None, known_queue=None):
    """Build the optional JSON fields outside the simulation lock."""
    output = dict(capture.metadata, doubt_token=None, queue_token=None)
    namespace = (output["session"], output["generation"])
    result, queue = capture.doubt, capture.queue
    if result is not None:
        traffic = result.traffic_evidence
        observations = _physical_excerpt(result.physical_observations)
        context = (result.rsu, result.region, result.trust_mode)
        scores = (result.behavioral_doubt, result.diagnostic_mean, result.sensitivity_interval, result.evidence_gap)
        token = _token("doubt", namespace, result.vehicle_id, result.presence_episode, context, scores,
                       result.m2, result.m3, traffic.evidence_id if traffic else None,
                       len(result.physical_observations), observations, result.physical_diagnostic)
        output.update(doubt_token=token, evaluated_at=result.evaluated_at, presence_episode=result.presence_episode)
        if token != known_doubt:
            output["doubt"] = dict(
                schema=result.schema, vehicle=result.vehicle_id, episode=result.presence_episode,
                presence_started_at=result.presence_started_at, rsu=result.rsu, region=result.region,
                trust_mode=result.trust_mode, behavioral_doubt=result.behavioral_doubt,
                diagnostic_mean=result.diagnostic_mean, sensitivity_interval=result.sensitivity_interval,
                evidence_gap=result.evidence_gap, m2=asdict(result.m2), m3=asdict(result.m3),
                traffic=_traffic_excerpt(traffic), physical_count=len(result.physical_observations),
                physical=[asdict(item) for item in observations],
                physical_diagnostic=asdict(result.physical_diagnostic) if result.physical_diagnostic else None,
            )
    if queue is not None:
        token = _token("queue", namespace, tuple(item.candidate_id for item in queue.pending), queue.totals)
        output["queue_token"] = token
        if token != known_queue:
            output["queue"] = dict(
                schema=queue.schema, pending_count=len(queue.pending),
                lanes=dict(Counter(item.lane.value for item in queue.pending)),
                pending=[asdict(item) for item in queue.pending[:PENDING_LIMIT]], totals=dict(queue.totals),
                recent=[asdict(event) for event in reversed(queue.recent_decisions[-HISTORY_LIMIT:])],
                pending_limit=PENDING_LIMIT, history_limit=HISTORY_LIMIT,
            )
    return output
