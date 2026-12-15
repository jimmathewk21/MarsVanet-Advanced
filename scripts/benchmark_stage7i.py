"""Measure the local request and publication gates with authorized fixtures."""

from email.message import Message
import json
from sys import getsizeof
from time import perf_counter_ns, process_time
from types import SimpleNamespace

from backend.api.server import Handler
from backend.core.rsu_intelligence import open_rsu_publisher
from backend.security.intelligence import IntelligenceKey
from backend.security.intelligence_transport import LoopbackPublisher
from backend.security.rsu_worker_group import RSUWorkerGroup
from scripts.benchmark_stage7d import percentiles
from scripts.benchmark_stage7h import handovers, host, proxy, rebinds


def measure(operation, repeats=4000):
    samples = []
    cpu = process_time()
    for _ in range(repeats):
        started = perf_counter_ns()
        operation()
        samples.append(perf_counter_ns() - started)
    return dict(n=repeats, us=percentiles(samples, 1e3), process_cpu_s=process_time() - cpu)


def dashboard_gate():
    host_name = '127.0.0.1:8765'
    origin = f'http://{host_name}'
    headers = Message()
    headers['Host'] = host_name
    headers['Origin'] = origin
    headers['Referer'] = origin + '/'
    headers['Sec-Fetch-Site'] = 'same-origin'
    handler = SimpleNamespace(headers=headers, server=SimpleNamespace(local_origins={host_name: origin}),
                              path='/api/run')
    assert Handler._local_request(handler)
    return measure(lambda: Handler._local_request(handler))


def publication_gate():
    sim = proxy(12, 1)
    reader = object()
    keys = tuple(IntelligenceKey(subject, 'serving') for subject in sim.vehicles)
    publisher = open_rsu_publisher(sim, 'RSU-1', reader, keys, expires_at=20.)
    for key in keys:
        publisher.refresh(key)
    snapshot = publisher.snapshot(reader)
    timings = {name: [] for name in ('scope', 'authentication', 'admission', 'availability')}
    bodies, frames = [], []
    with RSUWorkerGroup() as group, LoopbackPublisher(publisher.grant, group=group) as link:
        def send(message):
            started = perf_counter_ns()
            future = link.submit(message, logical_now=sim.t, ready_ns=started, prepared_ns=started)
            receipt = future.result(timeout=2.)
            assert receipt['status'] == 'APPLIED'
            return receipt

        initial = send(snapshot)
        scope_snapshot = measure(lambda: link._scope_rejection(snapshot))
        for index in range(120):
            sim.t += .05
            key = keys[index % len(keys)]
            sim.vehicles[key.subject].reputation = .8 if index // len(keys) % 2 == 0 else .9
            message = publisher.refresh(key)
            started = perf_counter_ns()
            assert link._scope_rejection(message) is None
            timings['scope'].append(perf_counter_ns() - started)
            receipt = send(message)
            timings['authentication'].append(receipt['authenticated'] - receipt['arrived'])
            timings['admission'].append(receipt['admitted'] - receipt['decoded_end'])
            timings['availability'].append(receipt['available'] - receipt['ready'])
            bodies.append(receipt['application_bytes'])
            frames.append(receipt['frame_bytes'])
        group_metrics = group.metrics()
        index_bytes = getsizeof(link._allowed_keys)
    return dict(n=120, us={name: percentiles(samples, 1e3) for name, samples in timings.items()},
                snapshot_scope=scope_snapshot, grant_index_bytes=index_bytes,
                snapshot_frame_bytes=initial['frame_bytes'], max_update_bytes=max(bodies),
                mean_framed_bytes=sum(frames) / len(frames), worker_memory=group_metrics['process_memory'],
                group_reaped=group.exitcode == 0)


def main():
    environment = host()
    if environment.get('available_ram', 1024**3) < 512 * 1024**2:
        raise SystemExit('Available RAM below 512 MiB')
    print(json.dumps(dict(environment=environment, dashboard_gate=dashboard_gate(), transport=publication_gate(),
                          grouped_handover=handovers('grouped'), grouped_recovery=rebinds()), indent=2))


if __name__ == '__main__':
    main()
