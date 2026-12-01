"""Bounded HTTP projection of the opt-in M2 observations."""
from dataclasses import asdict
from uuid import uuid4

from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.preprocessing import FEATURES, TIME_EPSILON, motion_context
from backend.security.m2_traffic.windows import WindowLengths


OPTIONS = {
    "collection": WindowLengths,
    "preprocessing": BaselineSettings,
    "evidence": EvidenceSettings,
}
DASHBOARD_SESSION = uuid4().hex
RAW_FIELDS = (
    "packets", "packets_per_second", "bytes_per_second",
    "packet_size_mean_bytes", "packet_size_min_bytes", "packet_size_max_bytes",
    "packet_size_variance_bytes2", "mean_interarrival_seconds",
    "interarrival_variance_seconds2", "burstiness_cv", "peer_concentration",
)


def parse_settings(values, current):
    if (not isinstance(values, dict) or values.keys() != OPTIONS.keys()
            or any(type(value) is not bool for value in values.values())):
        raise ValueError("Expected true/false for collection, preprocessing and evidence")
    if values["preprocessing"] and not values["collection"]:
        raise ValueError("Traffic preprocessing requires collection")
    if values["evidence"] and not values["preprocessing"]:
        raise ValueError("Structured evidence requires preprocessing")
    return tuple((prior or factory()) if values[key] else None
                 for (key, factory), prior in zip(OPTIONS.items(), current))


def settings_flags(settings):
    return {key: setting is not None for key, setting in zip(OPTIONS, settings)}


def settings_view(engine):
    active = settings_flags(engine.traffic_settings())
    pending = engine.next_traffic_settings
    return dict(active=active, next_run=settings_flags(pending) if pending is not None else active)


def _preprocessing_view(reading):
    """An actual Stage 2B reading when Stage 2C evidence is switched off."""
    baseline = reading["baseline"]
    features = []
    for feature in FEATURES:
        field = reading["features"][feature.name]
        raw = field["raw"]
        features.append(dict(
            name=feature.name, raw=raw, unit=field["unit"], scale=field["scale"],
            preprocessed=feature.scale(raw) if raw is not None else None,
            standardized=field["standardized"], deviation=field["deviation"],
            missing=field["missing"], invalid=field["invalid"],
            baseline_sample_sufficient=field["sample_sufficient"],
        ))
    now, width = reading["time"], reading["window_seconds"]
    observed = reading["observed_seconds"]
    return dict(
        feature_schema=reading["schema"], vehicle=reading["vehicle"], window="medium",
        window_start=max(0.0, now-width), window_end=now, window_seconds=width,
        context=asdict(reading["context"]), features=features,
        quality=dict(observation=reading["quality"], observed_seconds=observed,
                     coverage=min(1.0, observed/width), valid=reading["valid"],
                     complete=reading["quality"] == "complete", truncated=reading["truncated"],
                     context_stable=reading["context_stable"], baseline_available=baseline is not None),
        baseline=dict(version=reading["reference_version"], selection=reading["reference_reason"],
                      scope=baseline.key[0] if baseline else None, key=baseline.key if baseline else None,
                      sample_count=baseline.count if baseline else None,
                      distinct_vehicles=baseline.vehicles if baseline else None,
                      context_coverage=baseline.context_coverage if baseline else None,
                      updated_at=baseline.last_update if baseline else None,
                      age_seconds=reading["baseline_age_seconds"]),
    )


def traffic_view(engine, vehicle_id, known_raw, known_sample):
    """Read one selected vehicle while the caller holds the state snapshot lock."""
    vehicle = engine.vehicles.get(vehicle_id)
    active = bool(vehicle and vehicle.mobility_active)
    view = dict(schema="marsnet.m2.dashboard.v1", session=DASHBOARD_SESSION,
                generation=engine.traffic_generation,
                time=engine.t, vehicle=vehicle_id, active=active, settings=settings_view(engine),
                context=None, m2_state=None, raw_token=None, sample_token=None,
                sample_status="vehicle_unavailable")
    if not active:
        return view

    zone = engine.trust_catalog.lookup(vehicle.x, vehicle.y)[0].zone
    view["context"] = dict(rsu=vehicle.rsu, region=zone if zone != "fallback" else None)
    view["m2_state"] = vehicle.m2_stage if engine.config["m2_enabled"] else "DISABLED"
    collector = engine.traffic_features
    if collector is None:
        view["sample_status"] = "collection_disabled"
        return view
    record = collector.vehicles[vehicle_id]
    if record.since is None:
        view["sample_status"] = "awaiting_observation"
        return view

    raw_token = repr((DASHBOARD_SESSION, engine.traffic_generation, vehicle_id, record.since,
                      vehicle.rsu, zone, int(engine.t), engine.running))
    view["raw_token"] = raw_token
    if raw_token != known_raw:
        snapshot = engine.traffic_snapshot(vehicle_id)
        view["raw"] = dict(
            time=snapshot["time"],
            windows={name: dict(
                window_seconds=window["window_seconds"],
                observed_seconds=window["observed_seconds"], quality=window["quality"],
                outgoing={key: window["outgoing"][key] for key in RAW_FIELDS},
                incoming={key: window["incoming"][key] for key in RAW_FIELDS},
            ) for name, window in snapshot["windows"].items()},
        )

    preprocessing = engine.traffic_preprocessing
    if preprocessing is None:
        view["sample_status"] = "preprocessing_disabled"
        return view
    reading = preprocessing.latest.get(vehicle_id)
    if reading is None or reading["time"] < record.since:
        view["sample_status"] = "awaiting_observation"
        return view
    context = motion_context(record.motion)
    if (reading["context"].region != view["context"]["region"]
            or reading["context"].rsu != vehicle.rsu
            or context.rsu != vehicle.rsu
            or preprocessing.context_changed_since(vehicle_id, reading["time"])):
        view["sample_status"] = "context_transition"
        return view
    age = engine.t - reading["time"]
    if age < 0 or age > reading["window_seconds"] + TIME_EPSILON:
        view["sample_status"] = "stale_evidence"
        return view
    entry = engine.latest_traffic_evidence(vehicle_id)
    if engine.traffic_evidence is not None and (entry is None or entry.time != reading["time"]):
        view["sample_status"] = "awaiting_observation"
        return view
    token = repr((DASHBOARD_SESSION, engine.traffic_generation, vehicle_id, reading["time"]))
    view.update(sample_status="available", sample_token=token, sample_age_seconds=age)
    if token != known_sample:
        sample = asdict(entry) if entry is not None else _preprocessing_view(reading)
        reference = reading["baseline"]
        sample["reference_statistics"] = (
            {field.name: asdict(stats) for field, stats in zip(FEATURES, reference.features)
             if stats is not None} if reference else {}
        )
        view["sample"] = sample
    return view
