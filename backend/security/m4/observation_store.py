"""Bounded, delivered observation indexed by origin, root, ID and lane."""
from dataclasses import dataclass, replace

from .observations import EvidenceScope, Observation, Reading, applicability


@dataclass(frozen=True, slots=True)
class EvidenceMatches:
    usable: tuple[Observation, ...] = ()
    ambiguous: tuple[Observation, ...] = ()
    unknown: tuple[Observation, ...] = ()


def _lane(scope):
    return scope.coordinate_frame, scope.road_id, scope.lane_id


class ObservationStore:
    def __init__(self, limits):
        self.limits = limits
        self._records = {}
        self._ids = {}
        self._roots = set()
        self._lane_index = {}
        self._source_index = {}
        self._sizes = {}
        self._retained_bytes = 0
        self.revision = 0

    @property
    def retained_bytes(self):
        return self._retained_bytes

    def get(self, key, now):
        record = self._records.get(key)
        return record if record is not None and now < record.capture.expires_at else None

    def get_by_id(self, run_id, source_id, episode, observation_id, now):
        return self.get(self._ids.get((run_id, source_id, episode, observation_id)), now)

    def by_source(self, source, now):
        return tuple(record for key in self._source_index.get(source, ())
                     if (record := self.get(key, now)) is not None)

    def find(self, claim, now):
        scope = EvidenceScope.from_claim(claim)
        groups = {"usable": [], "ambiguous": [], "unknown": []}
        for key in self._lane_index.get(_lane(scope.lane), ()):
            if key.run_id != claim.key.run_id or key.source_id == claim.key.source_id:
                continue
            record = self.get(key, now)
            if record is not None:
                match = applicability(record.capture, scope)
                if match in groups:
                    # Stage 4C has no independent attribution of an obstruction to a subject.
                    if match == "usable" and claim.content.values.subject_id is not None:
                        match = "ambiguous"
                    groups[match].append(record)
        detections = [record for record in groups["usable"] if record.capture.reading is Reading.OBSTRUCTION]
        if len(detections) > 1:
            bounds = [record.capture.measured_scope.bounds for record in detections]
            if (max(box[0] for box in bounds) >= min(box[2] for box in bounds)
                    or max(box[1] for box in bounds) >= min(box[3] for box in bounds)):
                # The claim footprint spans disjoint detections. Do not pool their roots.
                groups["usable"] = [record for record in groups["usable"]
                                    if record.capture.reading is not Reading.OBSTRUCTION]
                groups["ambiguous"].extend(detections)
        return EvidenceMatches(**{key: tuple(value) for key, value in groups.items()})

    def admit(self, capture, receipt, size):
        key = capture.key
        existing = self._records.get(key)
        if existing is not None:
            return "duplicate" if existing.capture == capture else "capture_conflict"
        if key in self._roots:
            return "root_retired"
        identity = (key.run_id, key.source_id, key.episode, capture.observation_id)
        if identity in self._ids:
            return "observation_id_conflict"
        if len(self._roots) >= self.limits.root_ids:
            return "identity_capacity"
        source_records = self._source_index.get(key.source_id, ())
        if (len(self._records) >= self.limits.observations or len(source_records) >= self.limits.per_source
                or self._retained_bytes + size > self.limits.observation_bytes):
            return "repository_capacity"
        self._records[key] = Observation(capture, receipt)
        self._sizes[key] = size
        self._retained_bytes += size
        self._ids[identity] = key
        self._roots.add(key)
        self._source_index.setdefault(key.source_id, {})[key] = None
        self._lane_index.setdefault(_lane(capture.coverage.scope), {})[key] = None
        self.revision += 1
        return "accepted"

    def relay(self, capture, receipt, now):
        original = self.get(capture.key, now)
        if original is None or original.capture != capture or receipt.sender_id == capture.key.source_id:
            return "relay_rejected"
        seen_senders = {(path.sender_id, path.sender_episode) for path in original.relays}
        if ((receipt.sender_id, receipt.sender_episode) not in seen_senders
                and len(original.relays) < self.limits.relay_receipts):
            self._records[capture.key] = replace(original, relays=(*original.relays, receipt))
            self.revision += 1
        return "duplicate"

    def prune(self, now):
        for key, record in tuple(self._records.items()):
            if now < record.capture.expires_at:
                continue
            del self._records[key]
            self.revision += 1
            self._retained_bytes -= self._sizes.pop(key)
            for index, label in ((self._source_index, key.source_id),
                                 (self._lane_index, _lane(record.capture.coverage.scope))):
                entries = index[label]
                del entries[key]
                if not entries:
                    del index[label]
