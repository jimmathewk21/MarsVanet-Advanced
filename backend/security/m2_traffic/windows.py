"""Incremental simulation-time windows over timestamp buckets."""
from collections import Counter, deque
from dataclasses import dataclass, field
from math import isfinite, sqrt


@dataclass(frozen=True)
class WindowLengths:
    short: float = 1.0
    medium: float = 5.0
    long: float = 30.0

    def __post_init__(self):
        values = (self.short, self.medium, self.long)
        if (any(type(v) not in (int, float) or not isfinite(v) for v in values)
                or not .1 <= self.short < self.medium < self.long <= 120):
            raise ValueError("Expected 0.1 <= short < medium < long <= 120 seconds")

    def items(self):
        return (("short", self.short), ("medium", self.medium), ("long", self.long))


@dataclass
class Bucket:
    time: float
    packets: int = 0
    counts: Counter = field(default_factory=Counter)


class RollingWindow:
    def __init__(self, seconds, capacity):
        self.seconds = seconds
        self.capacity = capacity
        self.buckets = deque()
        self.counts = Counter()
        self.packets = 0
        self.gap_square_sum = 0.0
        self.discarded_through = None

    def advance(self, now):
        cutoff = now - self.seconds
        while self.buckets and self.buckets[0].time <= cutoff:
            self._remove_first()
        if self.discarded_through is not None and self.discarded_through <= cutoff:
            self.discarded_through = None

    def _remove_first(self):
        first = self.buckets.popleft()
        self.packets -= first.packets
        if self.buckets and first.packets:
            self.gap_square_sum -= (self.buckets[0].time - first.time) ** 2
        if len(self.buckets) < 2:
            self.gap_square_sum = 0.0
        for key, count in first.counts.items():
            self.counts[key] -= count
            if not self.counts[key]:
                del self.counts[key]
        return first.time

    def append(self, bucket):
        self.advance(bucket.time)
        if self.buckets and bucket.time == self.buckets[-1].time:
            previous = self.buckets.pop()
            self.buckets.append(Bucket(bucket.time, previous.packets + bucket.packets,
                                       previous.counts + bucket.counts))
            self.packets += bucket.packets
            self.counts.update(bucket.counts)
            return
        if len(self.buckets) == self.capacity:
            self.discarded_through = self._remove_first()
        if self.buckets and bucket.packets:
            self.gap_square_sum += (bucket.time - self.buckets[-1].time) ** 2
        self.buckets.append(bucket)
        self.packets += bucket.packets
        self.counts.update(bucket.counts)

    def interarrival(self):
        if self.packets < 2:
            return None, None, None
        gaps = self.packets - 1
        mean = (self.buckets[-1].time - self.buckets[0].time) / gaps
        variance = max(0.0, self.gap_square_sum / gaps - mean ** 2)
        return mean, variance, sqrt(variance) / mean if mean else None


class WindowSeries:
    """One packet direction or one signal timeline. Buckets are shared by windows."""
    def __init__(self, lengths, capacity):
        self.pending = None
        self.windows = {name: RollingWindow(seconds, capacity) for name, seconds in lengths.items()}

    def bucket(self, now):
        if self.pending is None or self.pending.time != now:
            self.flush()
            self.pending = Bucket(now)
        return self.pending

    def flush(self):
        if self.pending is not None:
            for window in self.windows.values():
                window.append(self.pending)
            self.pending = None

    def advance(self, now):
        self.flush()
        for window in self.windows.values():
            window.advance(now)
