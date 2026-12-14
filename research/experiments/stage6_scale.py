"""Stage 5 presence/publication proxy, without a larger network simulation."""
from collections import Counter
import json
import time
import tracemalloc
from types import SimpleNamespace

from backend.core.engine import SimEngine
from backend.security.stage5.evidence import Settings
from backend.security.stage5.runtime import Stage5
from backend.storage.trust_profiles import SYNTHETIC_CATALOG
from scripts.benchmark_stage5 import percentiles


def trial(count, rsus, *, memory=False):
    vehicles = {}
    for i in range(count):
        key = f"proxy-{i}"
        vehicles[key] = SimpleNamespace(id=key, x=100 if i % 2 == 0 else 700, y=100, speed=20, angle=0,
                                        rsu=f"RSU-{i % rsus}", mobility_active=True)
    sim = SimpleNamespace(t=0., vehicles=vehicles, trust_catalog=SYNTHETIC_CATALOG,
                          config=SimEngine().config)
    stage = Stage5(1, Settings())
    presence, delivery = [], []
    cpu = time.process_time()
    if memory:
        tracemalloc.start()
    for tick in range(200):
        sim.t = tick / 10
        begin = time.perf_counter_ns()
        stage.presence(sim, .1)
        stage.advance_models(sim.t)
        presence.append(time.perf_counter_ns()-begin)
        for key, v in vehicles.items():
            begin = time.perf_counter_ns()
            assert stage.component_result(v.rsu, key) is not None
            delivery.append(time.perf_counter_ns()-begin)
    retained, peak = tracemalloc.get_traced_memory() if memory else (None, None)
    if memory:
        tracemalloc.stop()
    return dict(vehicles=count, rsus=rsus, ticks=200, region_cells=len(stage.regions.cells),
                retained_identities=len(stage.active), serving=Counter(v.rsu for v in vehicles.values()),
                presence_us=percentiles(presence), scoped_read_us=percentiles(delivery),
                cpu_seconds=round(time.process_time()-cpu, 4), retained_traced_bytes=retained,
                peak_traced_bytes=peak, model_queue=int(stage.pending_inference is not None),
                network_measurement=False)


if __name__ == "__main__":
    print(json.dumps({"scope": "presence and scoped-result proxy",
                      "timing": [trial(n, r) for n, r in ((12, 3), (48, 6), (128, 12))],
                      "memory": [trial(n, r, memory=True) for n, r in ((12, 3), (48, 6), (128, 12))]},
                     indent=2, sort_keys=True))
