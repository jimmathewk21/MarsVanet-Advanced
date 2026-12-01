"""Imperfect synthetic captures from a narrow pose and an authorized truth view."""
from dataclasses import dataclass, replace
from math import atan2, degrees, hypot
from random import Random

from backend.security.m4.claims import COLLISION, identifier, number
from backend.security.m4.observations import (OBSERVATION_SCHEMA, Capture, CaptureKey, Coverage, Reading,
                                              SensorPose, contains)


@dataclass(frozen=True, slots=True)
class SensorSettings:
    range_m: float = 90.0
    field_of_view: float = 120.0
    min_visibility: float = .5
    false_detection_probability: float = .02
    missed_detection_probability: float = .10
    maximum_delay: float = .5
    uncertainty_m: float = .25
    lifetime: float = 12.0

    def __post_init__(self):
        number(self.range_m, 1, 1000)
        number(self.field_of_view, 1, 360)
        for value in (self.min_visibility, self.false_detection_probability, self.missed_detection_probability):
            number(value, 0, 1)
        number(self.maximum_delay, 0, 5)
        number(self.uncertainty_m, 0, 100)
        number(self.lifetime, .01, 30)
        if self.lifetime <= self.maximum_delay:
            raise ValueError("Observation lifetime must exceed its maximum delay")


class SyntheticSensor:
    """One independently seeded sensor stream per source/episode in a run."""

    def __init__(self, environment, *, seed=14, settings=SensorSettings()):
        self._environment = environment
        self._seed = seed
        self.settings = settings
        self._run = None
        self._sources = {}

    def _visible(self, pose, area):
        x, y, heading = pose.position
        x0, y0, x1, y1 = area.bounds
        for px, py in ((x0, y0), (x0, y1), (x1, y0), (x1, y1)):
            dx, dy = px - x, py - y
            if hypot(dx, dy) > self.settings.range_m:
                return False
            delta = (degrees(atan2(dy, dx)) - heading + 180) % 360 - 180
            if (dx or dy) and abs(delta) > self.settings.field_of_view / 2:
                return False
        return True

    def sample(self, pose: SensorPose, area, *, visibility=1.0, occluded=False):
        """Capture a scheduled area, independently of claims and communications."""
        visibility = number(visibility, 0, 1)
        source = identifier(pose.source_id)
        if self._run != pose.run_id:
            self._run, self._sources = pose.run_id, {}
        state = self._sources.get(source)
        if state is None or state[0] != pose.episode:
            if state is None and len(self._sources) >= 32:
                raise ValueError("Synthetic sensor source capacity exceeded")
            state = (pose.episode, Random(f"m4-sensor:{self._seed}:{source}:{pose.episode}"), 0)
        episode, rng, count = state
        self._sources[source] = (episode, rng, count + 1)
        detect, delay = rng.random(), rng.random() * self.settings.maximum_delay
        capable = not occluded and visibility >= self.settings.min_visibility and self._visible(pose, area)
        reading, measured = Reading.UNKNOWN, None
        if capable:
            extents = self._environment.visible_extents(area, pose.at)
            if len(extents) == 1 and contains(area, extents[0]):
                if detect >= self.settings.missed_detection_probability:
                    reading, measured = Reading.OBSTRUCTION, extents[0]
            elif not extents:
                if detect < self.settings.false_detection_probability:
                    x0, y0, x1, y1 = area.bounds
                    dx, dy = (x1 - x0) / 4, (y1 - y0) / 4
                    reading = Reading.OBSTRUCTION
                    measured = replace(area, bounds=(x0 + dx, y0 + dy, x1 - dx, y1 - dy))
                else:
                    reading = Reading.CHECKED_CLEAR
        root = f"capture-{count + 1}"
        key = CaptureKey(pose.run_id, source, pose.episode, root)
        return Capture(OBSERVATION_SCHEMA, key, f"obs-{count + 1}", "synthetic-forward-v1", COLLISION,
                       Coverage(area, pose.position, pose.at, pose.at, capable), pose.at, pose.at + delay,
                       pose.at + self.settings.lifetime, reading, measured, visibility if capable else 0.0,
                       self.settings.uncertainty_m)
