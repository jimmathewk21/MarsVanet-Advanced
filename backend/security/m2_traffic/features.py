"""Opt-in observations of the simulator. This module makes no policy decisions."""
from dataclasses import dataclass
from math import isfinite

from .windows import WindowLengths, WindowSeries


MAX_BUCKETS_PER_WINDOW = 4096
SAFETY_PORT = 5005
SAFETY_RESULTS = (
    "malformed", "identity_rejected", "unchecked", "consistent", "inconsistent",
    "duplicate", "older_timestamp", "future_timestamp", "inactive",
)


@dataclass
class VehicleTraffic:
    outgoing: WindowSeries
    incoming: WindowSeries
    signals: WindowSeries
    since: float | None = None
    motion: dict | None = None
    elevated_since: float | None = None
    elevation_known: bool = False


class TrafficFeatures:
    """Collect once per offered packet and consume a bounded per-vehicle snapshot."""
    def __init__(self, vehicle_ids, lengths=WindowLengths(), *, capacity=MAX_BUCKETS_PER_WINDOW):
        if type(capacity) is not int or not 1 <= capacity <= MAX_BUCKETS_PER_WINDOW:
            raise ValueError("Invalid traffic bucket capacity")
        self.lengths = lengths
        self.capacity = capacity
        self.vehicles = {vid: self._fresh() for vid in vehicle_ids}
        self._packet_sequence = -1
        self._packet_time = -1.0
        self.time = 0.0

    def _fresh(self):
        return VehicleTraffic(*(WindowSeries(self.lengths, self.capacity) for _ in range(3)))

    def _accept_time(self, now):
        if not isfinite(now) or now < self.time:
            return False
        self.time = now
        return True

    def observe_packet(self, now, sequence, packet, link, delivered):
        """Reject replays and out-of-order delivery to the collector, not to M2."""
        if sequence <= self._packet_sequence or now < self._packet_time or not self._accept_time(now):
            return False
        self._packet_sequence, self._packet_time = sequence, now
        source, destination = packet["source"], packet["destination"]
        category = link if link in ("V2V", "V2I", "I2V") else "unrouted"
        self._packet(source, "outgoing", now, packet, destination, category)
        if delivered:
            self._packet(destination, "incoming", now, packet, source, category)
        return True

    def _packet(self, vehicle_id, direction, now, packet, peer, category):
        record = self.vehicles.get(vehicle_id)
        if record is None or record.since is None:
            return
        bucket = getattr(record, direction).bucket(now)
        bucket.packets += 1
        size, protocol, port = packet["size"], packet["protocol"], packet["dst_port"]
        for name, value in (
            ("size", size), ("peer", peer), ("category", category),
            ("protocol", protocol), ("port", port),
        ):
            bucket.counts[name, value] += 1
        if protocol == "UDP" and port == SAFETY_PORT:
            bucket.counts["safety", "packets"] += 1

    def observe_safety(self, now, vehicle_id, result, *, adaptive=False, severity=None):
        record = self.vehicles.get(vehicle_id)
        if record is None or record.since is None or not self._accept_time(now):
            return
        if result not in SAFETY_RESULTS:
            raise ValueError("Unknown safety observation result")
        bucket = record.signals.bucket(now)
        bucket.counts["safety_result", result] += 1
        if adaptive and result in ("consistent", "inconsistent", "duplicate", "older_timestamp"):
            bucket.counts["safety_eligible", "adaptive"] += 1
        if severity is not None:
            bucket.counts["severity", severity] += 1

    def observe_motion(self, now, vehicle_id, *, active, speed_mps, rsu, associated_count,
                       zone, handovers):
        if not self._accept_time(now):
            return
        record = self.vehicles[vehicle_id]
        if not active:
            if record.since is not None:
                self.vehicles[vehicle_id] = self._fresh()
            return
        previous = record.motion
        if record.since is None:
            record.since = now
        dt = now - previous["time"] if previous is not None else 0
        acceleration = ((speed_mps - previous["speed_mps"]) / dt if dt > 0 else
                        previous["acceleration_mps2"] if previous is not None else None)
        completed = max(0, handovers - previous["handovers"]) if previous else 0
        if completed:
            record.signals.bucket(now).counts["motion", "handovers"] += completed
        record.motion = dict(time=now, speed_mps=speed_mps, acceleration_mps2=acceleration,
                             rsu=rsu, associated_vehicle_count=associated_count,
                             zone=zone, handovers=handovers)

    def observe_elevation(self, now, vehicle_id, above):
        if not self._accept_time(now):
            return
        record = self.vehicles[vehicle_id]
        record.elevation_known = above is not None and record.since is not None
        if not above or record.since is None:
            record.elevated_since = None
        elif record.elevated_since is None:
            record.elevated_since = now

    def snapshot(self, vehicle_id, now):
        """Materialize raw observations and derived statistics at simulation time."""
        if not isfinite(now) or now < self.time:
            raise ValueError("Traffic snapshot cannot go backwards in simulation time")
        self.time = now
        record = self.vehicles[vehicle_id]
        active = record.since is not None
        for series in (record.outgoing, record.incoming, record.signals):
            series.advance(now)
        readings = {}
        for name, seconds in self.lengths.items():
            elapsed = min(seconds, now - record.since) if active else 0.0
            outgoing, incoming, signals = (series.windows[name] for series in (
                record.outgoing, record.incoming, record.signals))
            gaps = any(w.discarded_through is not None for w in (outgoing, incoming, signals))
            quality = ("inactive" if not active else "truncated" if gaps else
                       "warming_up" if elapsed < seconds - 1e-9 else "complete")
            readings[name] = dict(window_seconds=seconds, observed_seconds=elapsed, quality=quality,
                                  outgoing=_traffic(outgoing, elapsed, active),
                                  incoming=_traffic(incoming, elapsed, active),
                                  **_signals(signals, elapsed, active))
        rates = {name: window["outgoing"]["packets_per_second"] for name, window in readings.items()
                 if window["quality"] == "complete"}
        short = rates.get("short")
        return dict(time=now, active=active, motion=dict(record.motion) if record.motion else None,
                    elevated_seconds=(now - record.elevated_since if record.elevated_since is not None else
                                      0.0 if record.elevation_known else None),
                    windows=readings, outgoing_rate_change={
                        f"short_vs_{name}_fraction": ((short - rates[name]) / rates[name]
                                                      if short is not None and rates.get(name) else None)
                        for name in ("medium", "long")
                    })


def _distribution(window, key):
    return {value: n for (name, value), n in window.counts.items() if name == key}


def _traffic(window, elapsed, active):
    valid = active and window.discarded_through is None
    packets = window.packets if valid else None
    sizes = _distribution(window, "size") if valid else {}
    byte_count = sum(size * n for size, n in sizes.items()) if valid else None
    size_mean = byte_count / packets if packets else None
    size_variance = (max(0.0, sum(n * (size - size_mean) ** 2 for size, n in sizes.items()) / packets)
                     if packets else None)
    gap, variance, burst = window.interarrival() if valid else (None, None, None)
    peers = _distribution(window, "peer") if valid else {}
    byte_rate = byte_count / elapsed if valid and elapsed else None
    safety_count = window.counts["safety", "packets"]
    return dict(packets=packets, bytes=byte_count,
                packets_per_second=packets / elapsed if valid and elapsed else None,
                bytes_per_second=byte_rate, bits_per_second=8 * byte_rate if byte_rate is not None else None,
                packet_size_mean_bytes=size_mean, packet_size_variance_bytes2=size_variance,
                packet_size_min_bytes=min(sizes, default=None), packet_size_max_bytes=max(sizes, default=None),
                mean_interarrival_seconds=gap, interarrival_variance_seconds2=variance, burstiness_cv=burst,
                unique_peers=len(peers) if valid else None,
                peer_concentration=max(peers.values()) / packets if peers else None,
                communication_counts=_distribution(window, "category") if valid else None,
                protocol_counts=_distribution(window, "protocol") if valid else None,
                destination_port_counts=_distribution(window, "port") if valid else None,
                safety_packets_per_second=safety_count / elapsed if valid and elapsed else None)


def _signals(window, elapsed, active):
    if not active or window.discarded_through is not None:
        return dict(safety=None, handovers=None, handovers_per_minute=None)
    counts = _distribution(window, "safety_result")
    total = sum(counts.values())
    scored = counts.get("consistent", 0) + counts.get("inconsistent", 0)
    eligible = window.counts["safety_eligible", "adaptive"]
    handovers = window.counts["motion", "handovers"]
    severity = _distribution(window, "severity")
    return dict(handovers=handovers, handovers_per_minute=60 * handovers / elapsed if elapsed else None,
                safety=dict(counts=counts, controller_observations=total, scored_observations=scored,
                            malformed_ratio=counts.get("malformed", 0) / total if total else None,
                            duplicate_ratio=counts.get("duplicate", 0) / eligible if eligible else None,
                            consistent_ratio=counts.get("consistent", 0) / scored if scored else None,
                            mean_severity=(sum(value * count for value, count in severity.items()) /
                                           sum(severity.values()) if severity else None)))
