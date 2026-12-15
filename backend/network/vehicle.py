"""Per-vehicle state and dashboard snapshots."""
from collections import Counter, deque
from dataclasses import dataclass, field
import math

from backend.security.m2_traffic.detector import md
from backend.security.m3_adaptive_trust.legacy import reputation_policy
from backend.security.m3_adaptive_trust.reputation import AdaptiveTrust


def dist(a: dict, b: dict) -> float:
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


@dataclass(frozen=True, slots=True)
class AssociationChange:
    previous_rsu: str | None
    simulated_at: float
    triggered_ns: int
    transfer_initiated_ns: int
    fenced_ns: int


@dataclass
class Vehicle:
    id: str
    route: int
    progress: float
    speed: float
    cruise_speed: float = 0.0
    mobility_active: bool = True
    movement: str = "cruising"
    committed_junction: tuple | None = None
    received: int = 0
    messages: Counter = field(default_factory=Counter)
    motion_trace: deque = field(default_factory=lambda: deque(maxlen=32))
    x: float = 0.0
    y: float = 0.0
    angle: float = 0.0
    rsu: str | None = None
    reputation: float = 1.0
    adaptive_trust: AdaptiveTrust | None = None
    valid_streak: int = 0
    tx_times: deque = field(default_factory=deque)
    high_since: float | None = None
    blocked_until: float = 0.0
    m2_stage: str = "NORMAL"
    meter_tokens: float = 0.0
    meter_current: int | None = None
    safety_acc: float = 0.0
    data_acc: float = 0.0
    flood_acc: float = 0.0
    sent: int = 0
    delivered: int = 0
    dropped: int = 0
    handovers: int = 0
    association_epoch: int = 0
    association_change: AssociationChange | None = None
    last_rsu: str | None = None
    last_report: dict | None = None
    last_safety_valid: bool = True
    last_invalid_reason: str = ""
    meter_buckets: dict = field(default_factory=dict)
    disconnected_at: float | None = None
    detector: object = field(default_factory=md.SourceState)
    meter_expires: float = 0.0
    m2_counter: int = 0
    m2_sample: tuple | None = None
    m2_next_poll: float = 0.0
    m2_rate: float = 0.0
    rate_above: bool | None = None
    rate_tracker: object = field(default_factory=lambda: md.PacketRateTracker(5.0))

    def snapshot(self, now: float, threshold: int, m3_enabled: bool) -> dict:
        m3_kbps, m3_label = reputation_policy(self.reputation) if m3_enabled else (None, "DISABLED")
        return {
            "id": self.id, "x": round(self.x, 2), "y": round(self.y, 2), "angle": round(self.angle, 1),
            "speed": round(self.speed, 1), "rsu": self.rsu, "reputation": round(self.reputation, 3),
            "m3_state": m3_label, "m3_kbps": m3_kbps,
            "m2_state": "BLOCK" if now < self.blocked_until else self.m2_stage,
            "pps": round(self.m2_rate, 2), "threshold": threshold,
            "sent": self.sent, "delivered": self.delivered, "dropped": self.dropped,
            "handovers": self.handovers, "last_safety_valid": self.last_safety_valid,
            "last_invalid_reason": self.last_invalid_reason,
            "mobility_active": self.mobility_active, "movement": self.movement,
            "received": self.received, "messages": dict(self.messages),
            "motion_trace": list(self.motion_trace),
        }
