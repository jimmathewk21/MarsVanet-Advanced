"""Selected local Stage 5 projection. No history or model weights leave the engine."""
from dataclasses import asdict

from backend.api.m2_traffic import DASHBOARD_SESSION
from backend.security.stage5.runtime import SCHEMA


def parse_settings(value):
    if type(value) is not dict or value.keys() != {"enabled"} or type(value["enabled"]) is not bool:
        raise ValueError("Expected an enabled Boolean for the next run")
    return value["enabled"]


def settings(engine):
    enabled = engine.stage5 is not None
    configured = engine.next_stage5_enabled
    return {"enabled": enabled, "next_run": enabled if configured is None else configured}


def capture(engine, source):
    live = engine.stage5
    subject = live.active.get(source) if live is not None else None
    model = engine.stage5_models
    meta = dict(schema=SCHEMA, session=DASHBOARD_SESSION, generation=engine.traffic_generation,
                time=engine.t, vehicle=source, settings=settings(engine),
                baseline=engine.config.get("trust_mode", "legacy"), physical_checks=engine.config["m3_enabled"],
                model_version=model.version if model is not None else None)
    if live is not None:
        meta["inferences"] = dict(alpha=live.regions.inferences, beta=live.beta_inferences,
                                  skipped_batches=live.skipped_inference)
        meta["channels"] = {key.value: dict(outcomes=dict(value), latest=live.last_channel.get(key))
                            for key, value in live.channel_outcomes.items()}
    if subject is None:
        return meta, None, None
    meta["routine_count"] = subject.routine.count
    meta["confidence_now"], meta["effective_now"] = subject.routine.aged(engine.t)
    meta["current_region"] = subject.region
    return meta, subject.snapshot, live.regions.published(subject.region)


def view(captured):
    meta, candidate, regional = captured
    return dict(meta, candidate=asdict(candidate) if candidate else None, regional=asdict(regional) if regional else None)
