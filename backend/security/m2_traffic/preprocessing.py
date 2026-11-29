"""Stage 2B feature schema and read-only transformation."""
from dataclasses import dataclass
from math import isfinite, log1p

SCHEMA = "marsnet.m2.preprocessing.v1"
TIME_EPSILON = 1e-8


@dataclass(frozen=True)
class Feature:
    name: str
    unit: str
    key: str
    direction: str
    log: bool
    floor: float
    maximum: float = 1e9

    def scale(self, value):
        return log1p(value) if self.log else value


FEATURES = (
    Feature("outgoing_pps", "packets/s", "packets_per_second", "outgoing", True, .25),
    Feature("outgoing_Bps", "bytes/s", "bytes_per_second", "outgoing", True, .25),
    Feature("incoming_pps", "packets/s", "packets_per_second", "incoming", True, .25),
    Feature("outgoing_burstiness", "coefficient of variation", "burstiness_cv", "outgoing", True, .15),
    Feature("outgoing_peer_share", "fraction", "peer_concentration", "outgoing", False, .05, 1),
    Feature("outgoing_mean_size", "bytes", "packet_size_mean_bytes", "outgoing", False, 16, 65535),
    Feature("outgoing_safety_pps", "packets/s", "safety_packets_per_second", "outgoing", True, .25),
)
VOLUME_FEATURES = FEATURES[:2]


@dataclass(frozen=True)
class Context:
    region: str | None
    rsu: str | None
    density: str | None
    mobility: str | None
    category: str | None = None

    def keys(self, seconds):
        # Scope comes first to keep keys distinct even when all labels coincide.
        if self.region and self.rsu and self.density and self.mobility and self.category:
            yield ("local", seconds, self.region, self.rsu, self.density, self.mobility, self.category)
        if self.region and self.category:
            yield ("regional", seconds, self.region, self.category)
        yield ("global", seconds)


def motion_context(motion):
    motion = motion or {}
    density = motion.get("associated_vehicle_count")
    speed = motion.get("speed_mps")
    if type(density) not in (int, float) or not 0 <= density <= 128:
        density = None
    if type(speed) not in (int, float) or not 0 <= speed <= 1e6:
        speed = None
    region = motion.get("zone")
    return Context(
        region if region != "fallback" else None,
        motion.get("rsu"),
        None if density is None else "sparse" if density <= 2 else "dense" if density >= 5 else "medium",
        None if speed is None else "slow" if speed < 5 else "fast" if speed >= 10 else "medium",
    )


@dataclass(frozen=True)
class Observation:
    vehicle: str
    time: float
    seconds: float
    quality: str
    context: Context
    raw: tuple
    invalid: tuple
    consistent: int
    suspicious_safety: bool

    @property
    def start(self):
        return self.time - self.seconds

    @property
    def eligible_quality(self):
        return self.quality == "complete" and not self.invalid


def _category(counts, packets):
    if not packets or not counts:
        return None
    category, count = min(counts.items(), key=lambda item: (-item[1], item[0]))
    return category if count / packets >= .60 else "mixed"


def prepare_observation(vehicle, snapshot, window="medium"):
    """Translate Stage 2A observations into a typed sample, without fitting."""
    reading = snapshot["windows"][window]
    now, seconds = snapshot["time"], reading["window_seconds"]
    if (type(now) not in (int, float) or not isfinite(now) or now < 0
            or type(seconds) not in (int, float) or not isfinite(seconds) or not .1 <= seconds <= 120):
        raise ValueError("Invalid observation time or window duration")
    quality = reading["quality"]
    if quality not in ("complete", "warming_up", "truncated", "inactive"):
        raise ValueError("Unknown observation quality")
    observed = reading["observed_seconds"]
    if type(observed) not in (int, float) or not 0 <= observed <= seconds + TIME_EPSILON:
        raise ValueError("Invalid observation coverage")
    if quality == "complete" and (not snapshot.get("active") or now + TIME_EPSILON < seconds
                                   or observed + TIME_EPSILON < seconds):
        quality = "warming_up" if snapshot.get("active") else "inactive"
    motion = motion_context(snapshot.get("motion"))
    outgoing = reading["outgoing"]
    context = Context(motion.region, motion.rsu, motion.density, motion.mobility,
                      _category(outgoing.get("communication_counts"), outgoing.get("packets")))
    raw, invalid = [], []
    for feature in FEATURES:
        value = reading[feature.direction].get(feature.key)
        if value is not None and (type(value) not in (int, float)
                                  or not 0 <= value <= feature.maximum):
            invalid.append(feature.name)
            value = None
        raw.append(value)
    safety = (reading.get("safety") or {}).get("counts") or {}
    return Observation(vehicle, now, seconds, quality, context, tuple(raw), tuple(invalid),
                       safety.get("consistent", 0),
                       any(n for key, n in safety.items() if key not in ("consistent", "unchecked")))


def robust_deviation(feature, value, stats):
    return (feature.scale(value) - stats.median) / max(1.4826 * stats.mad, feature.floor)


def transform(observation, reference, *, context_stable=True):
    """Apply a live or frozen reference. This function never fits or updates it."""
    if not observation.eligible_quality:
        row, reason = None, "invalid_features" if observation.invalid else observation.quality
    elif not context_stable:
        row, reason = None, "context_transition"
    else:
        row, reason = reference.select(observation)
    values = {}
    for index, (feature, value) in enumerate(zip(FEATURES, observation.raw)):
        stats = row.features[index] if row else None
        standardized = deviation = None
        if value is not None and stats is not None:
            if stats.std > 1e-9:
                standardized = (feature.scale(value) - stats.mean) / stats.std
            deviation = max(-1.0, min(1.0, robust_deviation(feature, value, stats) / 6))
        values[feature.name] = dict(
            raw=value, unit=feature.unit, scale="log1p" if feature.log else "identity",
            missing=value is None, invalid=feature.name in observation.invalid,
            sample_sufficient=stats is not None, standardized=standardized, deviation=deviation,
        )
    return dict(
        schema=SCHEMA, vehicle=observation.vehicle, time=observation.time,
        window_seconds=observation.seconds, quality=observation.quality,
        valid=observation.eligible_quality, truncated=observation.quality == "truncated",
        context=observation.context, context_stable=context_stable,
        reference_version=reference.version, reference_reason=reason,
        baseline=row, baseline_age_seconds=observation.time-row.last_update if row else None,
        features=values,
    )
