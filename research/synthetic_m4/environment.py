"""Synthetic labels and event truth. Runtime evidence code never imports this module."""
from dataclasses import asdict, dataclass

from backend.security.m4.claims import COLLISION, LaneScope, identifier, number, parse_scope
from backend.security.m4.observations import overlaps

MAX_EVENTS = 32


@dataclass(frozen=True, slots=True)
class ObstructionEvent:
    event_id: str
    scope: LaneScope
    start: float
    end: float
    event_type: str = COLLISION

    def __post_init__(self):
        identifier(self.event_id)
        number(self.start, 0, 1e9)
        number(self.end, 0, 1e9)
        scope = dict(asdict(self.scope), bounds=list(self.scope.bounds))
        parse_scope(scope)
        if self.start >= self.end or self.event_type != COLLISION:
            raise ValueError("Invalid synthetic obstruction")


class SyntheticEnvironment:
    def __init__(self, events=()):
        if (type(events) is not tuple or len(events) > MAX_EVENTS
                or any(type(event) is not ObstructionEvent for event in events)
                or len({event.event_id for event in events}) != len(events)):
            raise ValueError("Expected bounded synthetic events with unique IDs")
        self._events = events

    def visible_extents(self, area, at):
        """Only the sensor invokes this view of active synthetic geometry."""
        return tuple(event.scope for event in self._events
                     if event.start <= at < event.end and overlaps(event.scope, area))

    def offline_labels(self):
        return self._events
