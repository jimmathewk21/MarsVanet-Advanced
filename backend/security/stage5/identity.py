"""Run-local modeled identity and bounded continuity checks."""
from collections import OrderedDict
from dataclasses import dataclass
from math import cos, hypot, radians, sin

MAX_IDENTITIES = 128
MAX_ALTERNATIVES = 4


@dataclass(frozen=True, slots=True)
class Pose:
    x: float
    y: float
    speed_mps: float
    heading_deg: float


@dataclass(frozen=True, slots=True)
class Identity:
    time: float
    address: str
    pose: Pose
    score: float
    confidence: float
    effective: float
    half_life: float
    stamp: float


class IdentityHistory:
    def __init__(self, ttl):
        self.ttl = ttl
        self.addresses = OrderedDict()
        self.published = {}

    def remember(self, identity, record):
        self.addresses[identity] = record
        self.addresses.move_to_end(identity)
        if len(self.addresses) > MAX_IDENTITIES:
            self.addresses.popitem(last=False)

    @staticmethod
    def plausible(old, pose, seconds, acceleration, tolerance):
        if seconds > 5:
            return False
        dx = pose.x-old.x
        dy = pose.y-old.y
        heading = radians(old.heading_deg)
        backwards = dx*cos(heading)+dy*sin(heading) < -tolerance
        return (hypot(dx, dy) <= max(pose.speed_mps, old.speed_mps)*seconds+.5*acceleration*seconds**2+tolerance
                and abs(pose.speed_mps-old.speed_mps) <= acceleration*seconds+1e-9
                and not backwards)

    def restore(self, identity, address, pose, now, acceleration, tolerance):
        old = self.addresses.get(identity)
        if old is None or not 0 <= now-old.time <= self.ttl:
            if self.published.get(address) not in (None, identity):
                return None, "ADDRESS_AMBIGUOUS"
            if any(self.plausible(candidate.pose, pose, now-candidate.time, acceleration, tolerance)
                   for candidate in reversed(tuple(self.addresses.values())[-MAX_ALTERNATIVES:])
                   if 0 <= now-candidate.time <= 5):
                return None, "POSSIBLE_CONTINUITY_NO_TRANSFER"
            return None, "PROVISIONAL"
        if old.address != address or not self.plausible(old.pose, pose, now-old.time, acceleration, tolerance):
            return None, "AMBIGUOUS_CONTINUITY"
        factor = 2**(-(now-old.time)/old.half_life)
        return (old.score, old.confidence*factor, old.effective*factor, old.stamp), "RESTORED_MODELED_ID"
