"""Optional prestarted host for a bounded set of private RSU sessions."""

import multiprocessing as mp
from threading import Lock, Thread
from time import perf_counter_ns, process_time
import tracemalloc

from .intelligence_transport import IO_TIMEOUT, _memory, _worker, windows_process_memory


MAX_GROUP_SESSIONS = 8


def _serve_group(control, limit, trace):
    entry_ns = perf_counter_ns()
    cpu_start = process_time()
    if trace:
        tracemalloc.start()
    sessions = {}
    with control:
        try:
            control.send(entry_ns)
            while True:
                operation, *details = control.recv()
                sessions = {stream: worker for stream, worker in sessions.items() if worker.is_alive()}
                if operation == "bind":
                    sock, key, grant, timeout = details
                    if len(sessions) >= limit or grant.stream_id in sessions:
                        sock.close()
                        control.send(False)
                        continue
                    worker = Thread(target=_worker, args=(sock, key, grant, False, None, timeout, True), daemon=True)
                    worker.start()
                    sessions[grant.stream_id] = worker
                    control.send(True)
                else:
                    control.send(dict(active=len(sessions), cpu_seconds=process_time() - cpu_start,
                                      process_memory=windows_process_memory(), memory=_memory() if trace else None))
                    if operation == "stop":
                        return
        except (OSError, EOFError):
            return


class RSUWorkerGroup:
    """Own one process. Each scoped session has its own socket, key and cache.

    A group exit takes every session in that process offline. A channel fault
    in a healthy group does not close any other channel. The caller maintains
    lifecycle control and closes the group when it no longer needs it.
    """

    def __init__(self, *, capacity=4, timeout=IO_TIMEOUT, trace=False):
        if type(capacity) is not int or not 1 <= capacity <= MAX_GROUP_SESSIONS or not 0 < timeout <= IO_TIMEOUT:
            raise ValueError("Invalid worker group bounds")
        context = mp.get_context("spawn")
        self._control, peer = context.Pipe()
        self._guard = Lock()
        self._timeout = timeout
        self._closed = False
        self.exitcode = None
        self._process = context.Process(target=_serve_group, args=(peer, capacity, trace))
        self.started_ns = perf_counter_ns()
        try:
            self._process.start()
            peer.close()
            self.spawned_ns = perf_counter_ns()
            self.entry_ns = self._recv()
            self.ready_ns = perf_counter_ns()
        except BaseException:
            self.close(abort=True)
            raise
        finally:
            peer.close()

    def _recv(self):
        if not self._control.poll(self._timeout):
            raise TimeoutError("Worker group did not respond")
        return self._control.recv()

    def _request(self, *message):
        self._control.send(message)
        return self._recv()

    def _bind(self, sock, key, grant, timeout):
        with self._guard:
            if self._closed or self._process.exitcode is not None:
                raise OSError("Worker group unavailable")
            try:
                bound = self._request("bind", sock, key, grant, timeout)
            except (OSError, EOFError):
                # A timed-out reply cannot be reused for the next command.
                self._finish()
                raise
            if not bound:
                raise OSError("Worker group scope capacity exhausted")

    @property
    def exited(self):
        with self._guard:
            return self._closed or self._process.exitcode is not None

    def metrics(self):
        with self._guard:
            if self._closed:
                return None
            try:
                return self._request("metrics")
            except (OSError, EOFError):
                self._finish()
                raise

    def _finish(self):
        self._closed = True
        self._control.close()
        if self._process.pid is not None:
            self._process.join(self._timeout)
            if self._process.is_alive():
                self._process.terminate()
                self._process.join(self._timeout)
            self.exitcode = self._process.exitcode
            if self.exitcode is not None:
                self._process.close()

    def close(self, *, abort=False):
        with self._guard:
            if self._closed:
                return
            try:
                if not abort and self._process.exitcode is None:
                    self._request("stop")
            except (OSError, EOFError):
                pass
            finally:
                self._finish()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
