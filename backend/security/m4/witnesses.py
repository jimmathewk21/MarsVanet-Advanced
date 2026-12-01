"""Historical witness discovery from coverage descriptors and current endpoints."""
from dataclasses import dataclass

from .observations import CaptureKey, Coverage, EvidenceScope, contains, coverage_overlaps


@dataclass(frozen=True, slots=True)
class HistoricalCoverage:
    key: CaptureKey
    sensor_id: str
    coverage: Coverage


@dataclass(frozen=True, slots=True)
class WitnessEndpoint:
    source_id: str
    episode: int
    rsu: str | None


@dataclass(frozen=True, slots=True)
class PotentialWitness:
    source_id: str
    episode: int
    rsu: str | None
    coverage: HistoricalCoverage
    reachability: str


def discover_witnesses(claim, history, endpoints, used_roots, limit):
    scope = EvidenceScope.from_claim(claim)
    used_keys = set(used_roots)
    used_sources = {key.source_id for key in used_keys}
    candidates = {}
    for view in history:
        key = view.key
        if (key.run_id != claim.key.run_id or key.source_id == claim.key.source_id or key in used_keys
                or key.source_id in used_sources or not view.coverage.capable
                or not coverage_overlaps(view.coverage, scope)):
            continue
        endpoint = endpoints.get(key.source_id)
        same_episode = endpoint is not None and endpoint.episode == key.episode
        if endpoint is not None and not same_episode:
            continue  # An old coverage record cannot qualify the new endpoint.
        rsu = endpoint.rsu if same_episode else None
        rank = (rsu is None, not contains(view.coverage.scope, scope.lane), -view.coverage.covered_to,
                key.source_id, key.capture_id)
        prior = candidates.get(key.source_id)
        if prior is None or rank < prior[0]:
            candidates[key.source_id] = (
                rank, PotentialWitness(key.source_id, key.episode, rsu, view,
                                       "associated" if rsu else "unavailable"))
    return tuple(item for _, item in sorted(candidates.values(), key=lambda entry: entry[0])[:limit])
