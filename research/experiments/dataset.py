"""Shared Stage 2C dataset schema, canonical keys and label timing."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import isfinite

from backend.security.m2_traffic.baseline import BaselineSettings
from backend.security.m2_traffic.evidence import EvidenceSettings
from backend.security.m2_traffic.preprocessing import FEATURES
from backend.security.m2_traffic.windows import WindowLengths

DATASET_SCHEMA = "marsnet.m2.dataset.v1"
STEP_SECONDS = .1
SCENARIOS = ("normal", "flood", "misinformation", "combined")
VEHICLES = tuple(f"V{i:02}" for i in range(1, 13))
ATTACKER, VICTIM = "V07", "V02"
KEYS = ("record_id", "run_id", "vehicle_id", "window_start", "window_end")
PREDICTORS = ("outgoing_pps", "outgoing_Bps", "outgoing_burstiness", "outgoing_peer_share",
              "outgoing_mean_size")
PREDICTOR_FIELDS = {field.name: field for field in FEATURES if field.name in PREDICTORS}
FEATURE_COLUMNS = KEYS + tuple(column for name in PREDICTORS for column in (name, name + "_missing"))
LABEL_COLUMNS = KEYS + ("exposure", "attack_category", "attack_overlap_seconds",
                        "attack_start", "attack_end")
ARTIFACTS = ("features.csv", "labels.csv", "evidence.jsonl")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def object_hash(value):
    return sha256(canonical(value).encode("utf-8")).hexdigest()


def file_hash(path):
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def ticks(value):
    if type(value) not in (int, float) or not 0 <= value <= 3600:
        raise ValueError("Time must be finite and in [0, 3600] seconds")
    rounded = round(value*10)
    if abs(rounded - value*10) > 1e-8:
        raise ValueError("Times must align to 0.1 simulated seconds")
    return rounded


def seconds(tick):
    return tick / 10


@dataclass(frozen=True)
class DatasetSpec:
    seed: int = 14
    scenario: str = "normal"
    duration: float = 30
    attack_start: float | None = None
    attack_end: float | None = None
    windows: WindowLengths = WindowLengths()
    sample_every: float = 5
    baseline: BaselineSettings = BaselineSettings()
    evidence: EvidenceSettings = EvidenceSettings()
    mobility: str = "lane_v2"
    trust_mode: str = "adaptive"
    fit_until: float | None = None

    def __post_init__(self):
        if type(self.seed) is not int or not 0 <= self.seed <= 2**32-1:
            raise ValueError("Seed must be an integer from 0 to 2^32-1")
        if (self.scenario not in SCENARIOS or self.mobility not in ("lane_v2", "legacy")
                or self.trust_mode not in ("legacy", "adaptive")):
            raise ValueError("Unsupported scenario, mobility or trust mode")
        end = ticks(self.duration)
        medium = ticks(self.windows.medium)
        ticks(self.windows.short)
        ticks(self.windows.long)
        cadence = ticks(self.sample_every)
        if not cadence or cadence % medium:
            raise ValueError("Export cadence must be a positive multiple of the medium window")
        cutoff = self.fit_tick
        if self.fit_until is not None and (cutoff < medium or cutoff % medium):
            raise ValueError("Fit cutoff must be a positive multiple of the medium window")
        if self.scenario == "normal":
            if self.attack_start is not None or self.attack_end is not None:
                raise ValueError("Normal runs do not have an attack interval")
        elif (self.attack_start is None or self.attack_end is None
              or not cutoff <= ticks(self.attack_start) < ticks(self.attack_end) <= end):
            raise ValueError("Expected fit cutoff <= attack start < attack end <= duration")
        if not self.export_ticks():
            raise ValueError("No export window fits the requested run and fit cutoff")

    @property
    def fit_tick(self):
        return ticks(self.fit_until) if self.fit_until is not None else 0

    def export_ticks(self):
        width, cadence = ticks(self.windows.medium), ticks(self.sample_every)
        return tuple(tick for tick in range(cadence, ticks(self.duration)+1, cadence)
                     if tick-width >= self.fit_tick)


def decode_spec(value):
    return DatasetSpec(**dict(value, windows=WindowLengths(**value["windows"]),
                              baseline=BaselineSettings(**value["baseline"]),
                              evidence=EvidenceSettings(**value["evidence"])))


def config_dict(spec):
    config = asdict(spec)
    for name in ("duration", "attack_start", "attack_end", "sample_every", "fit_until"):
        if config[name] is not None:
            config[name] = seconds(ticks(config[name]))
    config["windows"] = {name: seconds(ticks(value)) for name, value in config["windows"].items()}
    for name in ("max_age", "bootstrap_pps", "bootstrap_bytes_per_second"):
        config["baseline"][name] = float(config["baseline"][name])
    config["evidence"]["deviation_threshold"] = float(config["evidence"]["deviation_threshold"])
    return config


def run_id(spec, software):
    return "m2-" + object_hash(dict(schema=DATASET_SCHEMA, config=config_dict(spec), software=software))[:24]


def prediction_columns():
    return {name: PREDICTOR_FIELDS[name].unit for name in PREDICTORS}


def row_key(identifier, vehicle, end, width):
    return dict(zip(KEYS, (f"{identifier}:{vehicle}:{end}", identifier, vehicle,
                          str(seconds(end-width)), str(seconds(end)))))


def label_for(spec, vehicle, end):
    if spec.scenario == "normal" or vehicle != ATTACKER:
        return dict(exposure="benign", attack_category="", attack_overlap_seconds="0.0",
                    attack_start="", attack_end="")
    width = ticks(spec.windows.medium)
    onset, finish = ticks(spec.attack_start), ticks(spec.attack_end)
    overlap = max(0, min(end, finish)-max(end-width, onset))
    return dict(exposure="attack" if overlap == width else "mixed" if overlap else "benign",
                attack_category=spec.scenario if overlap else "",
                attack_overlap_seconds=str(seconds(overlap)),
                attack_start=str(seconds(onset)) if overlap else "",
                attack_end=str(seconds(finish)) if overlap else "")


def scenario_events(spec):
    events = [dict(time=0, scenario="normal", event="run_started")]
    if spec.scenario != "normal":
        events.extend((dict(time=spec.attack_start, scenario=spec.scenario, event="attack_onset"),
                       dict(time=spec.attack_end, scenario="normal", event="attack_end")))
    return events


def read_json(text):
    def reject(value):
        raise ValueError(f"Non-finite JSON value: {value}")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    value = json.loads(text, parse_constant=reject, object_pairs_hook=unique)

    def finite(item):
        if isinstance(item, float) and not isfinite(item):
            reject(item)
        if isinstance(item, dict):
            for member in item.values():
                finite(member)
        elif isinstance(item, list):
            for member in item:
                finite(member)

    finite(value)
    return value
