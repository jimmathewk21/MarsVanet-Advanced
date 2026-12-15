"""Optional authenticated Windows loopback publication facility.

Only a supervisor-spawned, scoped worker receives the connected socket and key.
Normal application startup and the serving packet path do not use this module.
"""

from concurrent.futures import Future
import gc
import hmac
import json
import multiprocessing as mp
from queue import Empty, Full, Queue
import secrets
import socket
from struct import Struct
import sys
from threading import Lock, Thread
from time import get_clock_info, monotonic, perf_counter_ns, process_time, thread_time
import tracemalloc

from .intelligence import (
    CLASSIFICATION, IntelligenceKey, IntelligenceScope, Publication, RSUIntelligenceCache,
    decode_publication, encode_publication,
)

MAX_FRAME = 96 * 1024
MAX_PENDING = 16
MAX_SAMPLE_AGE_NS = 250_000_000
READ_LEASE_NS = 2_000_000_000
IO_TIMEOUT = 5.
HEADER = Struct("!IQ")  # payload length, directional frame sequence
SAMPLE = Struct("!dQ")  # controller logical time, shared host monotonic stamp
TAG_BYTES = 32
FRAME_OVERHEAD = HEADER.size + TAG_BYTES


class ProtocolError(ValueError):
    pass


class AuthenticationError(ProtocolError):
    pass


class Channel:
    """An ordered channel with distinct authentication domains in each direction."""

    def __init__(self, sock, key, *, controller, io_timeout=IO_TIMEOUT):
        if (sock.family != socket.AF_INET or sock.getsockname()[0] != "127.0.0.1"
                or sock.getpeername()[0] != "127.0.0.1" or len(key) != TAG_BYTES):
            raise ProtocolError("Expected a keyed IPv4 loopback socket pair")
        self.sock, self.key = sock, key
        self.send_domain, self.receive_domain = (b"C", b"R") if controller else (b"R", b"C")
        self.sent = self.received = 0
        self.io_timeout = io_timeout
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def send(self, payload):
        if not 0 < len(payload) <= MAX_FRAME:
            raise ProtocolError("Invalid frame size")
        header = HEADER.pack(len(payload), self.sent)
        tag = hmac.digest(self.key, self.send_domain + header + payload, "sha256")
        self.sock.settimeout(self.io_timeout)
        submitted = perf_counter_ns()
        self.sock.sendall(header + payload + tag)
        self.sent += 1
        return submitted

    def _read(self, count, deadline):
        data = bytearray(count)
        remaining = memoryview(data)
        while remaining:
            timeout = deadline - monotonic()
            if timeout <= 0:
                raise TimeoutError("Frame deadline")
            self.sock.settimeout(timeout)
            received = self.sock.recv_into(remaining)
            if not received:
                raise EOFError("Publication peer disconnected")
            remaining = remaining[received:]
        return data

    def receive(self, *, idle=False):
        if idle:
            # The supervisor handed this worker one connected socket. An idle
            # peer takes no scheduling work and closing it wakes the worker.
            self.sock.settimeout(None)
            first = self.sock.recv(1)
            if not first:
                raise EOFError("Publication peer disconnected")
        else:
            first = b""
        deadline = monotonic() + self.io_timeout
        header = first + self._read(HEADER.size - len(first), deadline)
        size, sequence = HEADER.unpack(header)
        if not 0 < size <= MAX_FRAME or sequence != self.received:
            raise ProtocolError("Invalid frame size or sequence")
        body = self._read(size + TAG_BYTES, deadline)
        arrived = perf_counter_ns()
        payload = bytes(body[:size])
        expected = hmac.digest(self.key, self.receive_domain + header + payload, "sha256")
        if not hmac.compare_digest(expected, body[size:]):
            raise AuthenticationError("Invalid frame authentication")
        self.received += 1
        return payload, arrived, perf_counter_ns()


class ReplicaClock:
    """Project the controller's latest logical time at one second per wall second."""

    def __init__(self, logical, stamp):
        self.logical, self.stamp = logical, stamp
        self.last_sample = logical
        self.sample_stamp = None

    def sample(self, logical, stamp):
        now = perf_counter_ns()
        age = now - stamp
        if not self.last_sample <= logical <= 1e12 or not 0 <= age <= MAX_SAMPLE_AGE_NS:
            raise ProtocolError("Stale or invalid controller clock sample")
        gap = self.sample_stamp is not None and stamp - self.sample_stamp > READ_LEASE_NS
        previous = min(now, self.sample_stamp + READ_LEASE_NS) if self.sample_stamp is not None else self.stamp
        self.logical = max(logical + age / 1e9, self.logical + max(0, previous - self.stamp) / 1e9)
        self.stamp, self.sample_stamp = now, stamp
        self.last_sample = logical
        return gap

    def __call__(self):
        now = perf_counter_ns()
        if self.sample_stamp is not None and now - self.sample_stamp > READ_LEASE_NS:
            return float("inf")
        return self.logical + max(0, now - self.stamp) / 1e9

    def read_deadline_ns(self, expires_at):
        return min(self.sample_stamp + READ_LEASE_NS, self.stamp + int((expires_at - self.logical) * 1e9))


def _memory():
    gc.collect()
    return tracemalloc.get_traced_memory()


def windows_process_memory():
    if sys.platform != "win32":
        return None
    import ctypes as c
    import ctypes.wintypes as w

    class Counters(c.Structure):
        _fields_ = [("size", w.DWORD), ("faults", w.DWORD)] + [
            (label, c.c_size_t) for label in
            ("peak", "current", "pool_peak_paged", "pool_paged",
             "pool_peak_nonpaged", "pool_nonpaged", "pagefile", "pagefile_peak")
        ]

    class Extended(Counters):
        _fields_ = [("private_commit", c.c_size_t), ("private_working_set", c.c_size_t),
                    ("shared_commit", c.c_uint64)]

    class PrivateCommit(Counters):
        _fields_ = [("private_commit", c.c_size_t)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = w.HANDLE
    query = c.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    query.argtypes = (w.HANDLE, c.c_void_p, w.DWORD)
    query.restype = w.BOOL
    for layout in (Extended, PrivateCommit, Counters):
        counters = layout(size=c.sizeof(layout))
        if query(kernel.GetCurrentProcess(), c.byref(counters), counters.size):
            return dict(working_set=counters.current, peak_working_set=counters.peak,
                        private_working_set=getattr(counters, "private_working_set", None),
                        private_commit=getattr(counters, "private_commit", None),
                        peak_private_commit=counters.pagefile_peak,
                        shared_commit=getattr(counters, "shared_commit", None))


def windows_working_set():
    memory = windows_process_memory()
    return [memory["working_set"], memory["peak_working_set"]] if memory else None


def _worker(sock, key, grant, trace, consume, io_timeout, grouped=False):
    entry_ns = perf_counter_ns()
    cpu_clock = thread_time if grouped else process_time
    cpu_start = cpu_clock()
    if trace:
        tracemalloc.start()
        memory_start = _memory()[0]
    reader = object()
    clock = ReplicaClock(grant.started_at, perf_counter_ns())
    scope = IntelligenceScope(grant, reader, clock, lambda key: True)
    cache = RSUIntelligenceCache(scope, reader)
    try:
        with sock:
            channel = Channel(sock, key, controller=False, io_timeout=io_timeout)
            initialized_ns = perf_counter_ns()
            while True:
                payload, arrived, authenticated = channel.receive(idle=True)
                if payload == b"C":
                    info = get_clock_info("perf_counter")
                    report = {"clock": perf_counter_ns(), "implementation": info.implementation,
                              "resolution": info.resolution, "worker_entry_ns": entry_ns,
                              "worker_initialized_ns": initialized_ns}
                elif payload == b"X":
                    memory = windows_process_memory()
                    report = {"cpu_seconds": cpu_clock() - cpu_start,
                              "memory": _memory() if trace else None,
                              "memory_start": memory_start if trace else None,
                              "process_memory": memory,
                              "working_set": [memory["working_set"], memory["peak_working_set"]] if memory else None}
                elif payload[:1] == b"P" and len(payload) > 1 + SAMPLE.size:
                    if clock.sample(*SAMPLE.unpack_from(payload, 1)):
                        cache.invalidate()
                    decoded = perf_counter_ns()
                    message = decode_publication(payload[1 + SAMPLE.size:])
                    decoded_end = perf_counter_ns()
                    status = cache.admit(scope, message)
                    admitted = perf_counter_ns()
                    # A successful admission exposes the authorized state
                    # synchronously. Reads below exercise the separate access path.
                    delivered = []
                    if status == "APPLIED":
                        for row_key, _ in message.records:
                            record = cache.read(reader, row_key, classification=CLASSIFICATION[row_key.kind])
                            if record is not None:
                                delivered.append((row_key, record))
                    read = perf_counter_ns()
                    if consume is not None:
                        for row_key, record in delivered:
                            consume(row_key, record)
                    report = dict(status=status, arrived=arrived, authenticated=authenticated,
                                  decoded=decoded, decoded_end=decoded_end, admitted=admitted,
                                  available=admitted if status == "APPLIED" else None, read=read,
                                  readable_until=clock.read_deadline_ns(min(record.expires_at for _, record in delivered))
                                  if delivered else None,
                                  present=len(delivered))
                else:
                    raise ProtocolError("Unexpected message type")
                channel.send(json.dumps(report, separators=(",", ":")).encode("ascii"))
                if payload == b"X":
                    return
    except (OSError, EOFError, ValueError, TypeError):
        # A bad peer loses this isolated session. No payloads or secrets enter logs.
        return
    finally:
        scope._closed = True


class LoopbackPublisher:
    """Bounded controller-side sender for one private RSU session.

    The caller prepares publication under its usual Stage 7D rules. Enqueueing
    never waits for network I/O. The sender can own a worker or bind to an
    explicitly provided worker group. Recovery uses a new key and snapshot.
    """

    def __init__(self, grant, *, trace=False, capacity=MAX_PENDING, consume=None, io_timeout=IO_TIMEOUT, group=None):
        if type(capacity) is not int or not 1 <= capacity <= MAX_PENDING:
            raise ValueError("Invalid outbound queue capacity")
        if not 0 < io_timeout <= IO_TIMEOUT:
            raise ValueError("Invalid transport timeout")
        if group is not None and (trace or consume is not None):
            raise ValueError("Use group diagnostics for a grouped session")
        self._io_timeout = io_timeout
        self._queue = Queue(maxsize=capacity)
        self._guard = Lock()
        self._failure = None
        self._closing = False
        self.high_water = 0
        self.stats = None
        self.worker_exitcode = None
        self._group = group
        self._grant = grant
        self._allowed_keys = frozenset(grant.keys)
        self.rsu = grant.rsu
        local, remote = socket.socketpair(socket.AF_INET)
        self._socket = local
        key = secrets.token_bytes(TAG_BYTES)
        self._process = None
        try:
            self.spawn_started_ns = perf_counter_ns()
            if group is None:
                self._process = mp.get_context("spawn").Process(target=_worker,
                                                               args=(remote, key, grant, trace, consume, io_timeout))
                self._process.start()
            else:
                group._bind(remote, key, grant, io_timeout)
            self.spawn_returned_ns = perf_counter_ns()
            self._channel = Channel(local, key, controller=True, io_timeout=io_timeout)
            self._channel.send(b"C")
            _, _, self.authenticated_ns = self._channel.receive()
            sent = self._channel.send(b"C")
            data, arrived, _ = self._channel.receive()
            self.clock = json.loads(data)
            info = get_clock_info("perf_counter")
            if (not info.monotonic or info.adjustable
                    or self.clock["implementation"] != info.implementation
                    or not sent <= self.clock["clock"] <= arrived):
                raise ProtocolError("Worker clock is outside the local monotonic bracket")
            self.clock.update(bracket_ns=arrived - sent, local_resolution=info.resolution)
            self.connected_ns = perf_counter_ns()
        except BaseException:
            local.close()
            if self._process is not None and self._process.pid is not None:
                self._reap()
            raise
        finally:
            remote.close()
        self._thread = Thread(target=self._run, name="marsnet-rsu-publication", daemon=True)
        self._thread.start()

    @property
    def grant(self):
        return self._grant

    @property
    def connected(self):
        return self._failure is None and not self._closing

    @property
    def failure(self):
        return self._failure

    @property
    def worker_exited(self):
        if self._group is not None:
            return self._group.exited
        with self._guard:
            return self.worker_exitcode is not None or self._process.exitcode is not None

    @property
    def reaped(self):
        return (self._group is not None or self.worker_exitcode is not None) and not self._thread.is_alive()

    def _fail(self, reason):
        self._failure = reason
        try:
            self._socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def submit(self, message, *, logical_now, ready_ns, prepared_ns, prepare_started_ns=None):
        """Return a receipt future, or None on overload or disconnection.

        Check the destination grant before any bytes can leave the controller.
        The authenticated receiver independently checks admission and freshness.
        """
        sample_ns = perf_counter_ns()
        with self._guard:
            if self._failure is not None or self._closing:
                return None
            future = Future()
            rejection = self._scope_rejection(message)
            if rejection:
                future.set_result(dict(status=rejection, available=None, present=0, application_bytes=0,
                                       frame_bytes=0))
                return future
            future.set_running_or_notify_cancel()
            try:
                self._queue.put_nowait((message, logical_now, ready_ns, prepare_started_ns or ready_ns,
                                       prepared_ns, sample_ns, future))
            except Full:
                self._fail("QUEUE_FULL")
                return None
            self.high_water = max(self.high_water, self._queue.qsize())
            return future

    def _scope_rejection(self, message):
        grant = self._grant
        if (type(message) is not Publication or type(message.generation) is not int
                or (message.issuer, message.rsu, message.stream_id, message.generation)
                != (grant.issuer, grant.rsu, grant.stream_id, grant.generation)
                or type(message.records) is not tuple or len(message.records) > len(self._allowed_keys)):
            return "INVALID"
        for row in message.records:
            if (type(row) is not tuple or len(row) != 2 or type(row[0]) is not IntelligenceKey
                    or type(row[0].subject) is not str or type(row[0].kind) is not str):
                return "INVALID"
            if row[0] not in self._allowed_keys:
                return "UNAUTHORIZED"
        return None

    def _run(self):
        future = None
        try:
            while self._failure is None:
                item = self._queue.get()
                if item is None:
                    if self._failure is None:
                        self._channel.send(b"X")
                        self.stats = json.loads(self._channel.receive()[0])
                    break
                message, logical, ready, prepare_started, prepared, sample, future = item
                started = perf_counter_ns()
                body = encode_publication(message)
                serialized = perf_counter_ns()
                payload = b"P" + SAMPLE.pack(logical, sample) + body
                sent = self._channel.send(payload)
                reply, acknowledged, _ = self._channel.receive()
                result = json.loads(reply)
                result.update(ready=ready, prepare_started=prepare_started, prepared=prepared,
                              queued=sample, serialization_started=started,
                              serialized=serialized, sent=sent, acknowledged=acknowledged,
                              application_bytes=len(body), frame_bytes=len(payload) + len(reply) + 2 * FRAME_OVERHEAD,
                              acknowledgement_bytes=len(reply), snapshot=message.snapshot,
                              rsu=self.rsu, logical=logical)
                future.set_result(result)
                future = None
        except (OSError, EOFError, ValueError, TypeError) as exc:
            with self._guard:
                if self._failure is None:
                    if isinstance(exc, AuthenticationError):
                        self._fail("AUTHENTICATION_FAILED")
                    elif isinstance(exc, ProtocolError):
                        self._fail("PROTOCOL_REJECTED")
                    else:
                        self._fail("TRANSPORT_FAILED")
        finally:
            self._socket.close()
            self._channel.key = b""  # Drop the sender's key reference when the session ends.
            if future is not None:
                future.set_exception(ProtocolError(self._failure or "CLOSED"))
            while True:
                try:
                    item = self._queue.get_nowait()
                except Empty:
                    break
                if item is not None:
                    item[-1].set_exception(ProtocolError(self._failure or "CLOSED"))

    def _reap(self):
        self._process.join(timeout=self._io_timeout)
        if self._process.is_alive():
            self._process.terminate()
            self._process.join(timeout=self._io_timeout)
        with self._guard:
            self.worker_exitcode = self._process.exitcode
            if self.worker_exitcode is not None:
                self._process.close()

    def close(self, *, abort=False):
        with self._guard:
            if self._closing:
                return
            self._closing = True
            if abort and self._failure is None:
                self._fail("ABORTED")
        try:
            self._queue.put(None, timeout=self._io_timeout)
        except Full:
            with self._guard:
                if self._failure is None:
                    self._fail("CLOSE_TIMEOUT")
        self._thread.join(timeout=2 * self._io_timeout)
        if self._thread.is_alive():
            with self._guard:
                self._fail("CLOSE_TIMEOUT")
            self._thread.join(timeout=self._io_timeout)
        if self._process is not None:
            self._reap()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
