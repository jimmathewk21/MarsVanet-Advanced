"""Measure the portable inference kernel and demonstrate regional evidence states."""
from dataclasses import asdict
import json
from time import perf_counter_ns

from backend.security.stage5.evidence import Settings
from backend.security.stage5.models import Forest, MAX_DEPTH, MAX_TREES, Models, read_tree
from backend.security.stage5.region import Incident
from research.experiments.stage6_regional import Coverage, RegionalBetaStudy, compare_coverage
from scripts.benchmark_stage5 import percentiles


def inference_fixture():
    def tree(depth, nodes):
        index = len(nodes)
        nodes.append(None)
        if depth == MAX_DEPTH:
            nodes[index] = [-1, 0., None, None]
        else:
            left = tree(depth+1, nodes)
            right = tree(depth+1, nodes)
            nodes[index] = [depth % 3, .5, left, right]
        return index

    raw = []
    tree(0, raw)
    forest = Models("synthetic-kernel-fixture", (Forest("beta", (read_tree(raw, "beta"),)*MAX_TREES,
                                                        ((0., 1.),)*3),))
    results = {}
    for label, values, expected in (("supported", (.4, .8, .7), 0.), ("abstained", (1.1, .8, .7), None)):
        assert forest.predict("beta", values) == expected
        timings = []
        for _ in range(1024):
            begin = perf_counter_ns()
            forest.predict("beta", values)
            timings.append(perf_counter_ns()-begin)
        results[label] = percentiles(timings)
    return dict(schema="marsnet.stage6.inference-kernel-fixture.v1", trees=MAX_TREES, depth=MAX_DEPTH,
                timings_us=results, fitted=False, worker_queue_included=False)


def regional_fixture():
    atlas = RegionalBetaStudy(Settings(), (("fixture-adjudicator", "west"),))
    atlas.accrue({"west": 24}, 5., 5.)
    atlas.publish(5.)
    unavailable = atlas.results["west"]
    atlas.accrue({"west": 24}, 15., 10., coverage={"west": Coverage(24, 24, 18.)})
    atlas.publish(15.)
    zero = atlas.results["west"]
    for i, now in enumerate((15., 18., 19.)):
        event = Incident("west", f"fixture-{i}", now, .6,
                         (("witness1", f"root-{i}-1", "group1"), ("witness2", f"root-{i}-2", "group2")),
                         "synthetic_fixture")
        assert atlas.admit("fixture-adjudicator", event, now, attack_adjudicated=True)
    atlas.accrue({"west": 24}, 22., 7., coverage={"west": Coverage(24, 20, 15.)})
    atlas.publish(22.)
    observed = atlas.results["west"]
    atlas.accrue({"west": 24}, 30., 8.)
    atlas.publish(30.)
    return dict(states=[asdict(value) for value in (unavailable, zero, observed, atlas.results["west"])],
                placement=compare_coverage(.10, .40, observed), classification="synthetic_contract_fixture")


if __name__ == "__main__":
    print(json.dumps(dict(inference=inference_fixture(), regional=regional_fixture()), indent=2, allow_nan=False))
