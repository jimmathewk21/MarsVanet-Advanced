"""Isolated M4 dependency/uncertainty and regional coverage controls."""
import argparse
from dataclasses import asdict, dataclass, replace
import gc
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from time import perf_counter_ns, process_time
import tracemalloc

from backend.core.engine import SimEngine
from backend.security.m4.assessment import Disposition
from backend.security.m4.ingress import ApplicationSettings
from backend.security.m4.observation_store import EvidenceMatches
from backend.security.m4.observations import CaptureKey
from backend.security.stage5.evidence import Settings
from backend.security.stage5.region import Incident
from research.experiments.stage6_regional import Coverage, RegionalBetaStudy
from research.experiments.stage6_witnesses import assess, build_cases
from scripts.benchmark_stage5 import percentiles
from tests.unit.test_m4_evidence_collection import issue_claim

MAX_STUDY_DOMAINS = 8
DECISIVE = {Disposition.CORROBORATED, Disposition.CONTRADICTED}


@dataclass(frozen=True, slots=True)
class DomainEvidence:
    """Explicit trusted fixture metadata outside the M4 wire contract."""
    root: CaptureKey
    source_domain: str
    observation_domain: str

    def __post_init__(self):
        if type(self.root) is not CaptureKey or not all(
                type(value) is str and 0 < len(value) <= 80
                for value in (self.source_domain, self.observation_domain)):
            raise ValueError("Invalid trusted study domain record")


def dependency_gate(assessment, domains):
    if assessment.disposition not in DECISIVE:
        return assessment.disposition.value
    if len(domains) > MAX_STUDY_DOMAINS or len(assessment.groups) > MAX_STUDY_DOMAINS:
        return "UNRESOLVED_DEPENDENCY"
    by_root = {}
    for item in domains:
        if type(item) is not DomainEvidence or by_root.setdefault(item.root, item) != item:
            return "UNRESOLVED_DEPENDENCY"
    direction = 1 if assessment.disposition is Disposition.CORROBORATED else -1
    supported = [by_root[group.representative] for group in assessment.groups
                 if group.direction == direction and group.full_coverage and not group.disputed and group.weight > 0
                 and group.representative in by_root]
    if any(a.source_domain != b.source_domain and a.observation_domain != b.observation_domain
           for a, b in combinations(supported, 2)):
        return assessment.disposition.value
    return "UNRESOLVED_DEPENDENCY"


def witness_cases():
    old = build_cases()
    genuine = old["true_two_attested"]
    false_pair = replace(genuine, truth_present=False)
    hidden = old["false_three_separate_installations"]

    def provenance(case, same_source=False, same_condition=False):
        return tuple(DomainEvidence(row.capture.key, "shared-source" if same_source else f"source-{i}",
                                    "shared-condition" if same_condition else f"condition-{i}")
                     for i, row in enumerate(case.matches.usable))

    return {
        "genuine_separate": (genuine, provenance(genuine)),
        "genuine_shared_condition": (genuine, provenance(genuine, same_condition=True)),
        "genuine_unknown": (genuine, ()),
        "false_known_chain": (old["false_pair_shared"], ()),
        "false_retransmitted_root": (old["false_relays_of_one_capture"], ()),
        "false_shared_condition": (false_pair, provenance(false_pair, same_condition=True)),
        "false_shared_information": (false_pair, provenance(false_pair, same_source=True)),
        "false_hidden_coordination": (hidden, provenance(hidden)),
        "conflicting_reports": (old["false_with_conflict"], ()),
        "no_observations": (replace(genuine, matches=EvidenceMatches(), annotations=()), ()),
    }


def regional_case(coverage_present, incidents_present):
    study = RegionalBetaStudy(Settings(), (("fixture-adjudicator", "west"),))
    known = {"west": Coverage(24, 24, 18.)}
    study.accrue({"west": 24}, 5., 5., coverage=known if coverage_present else {})
    admissions = []
    fixtures = []
    for i, time in enumerate((5., 10., 15.)):
        if incidents_present:
            event = Incident("west", f"episode-{i}", time, .7,
                             (("independent1", f"root-{i}-a", "group-a"),
                              ("independent2", f"root-{i}-b", "group-b")), "synthetic_fixture")
            fixtures.append(dict(time=time, severity=.7, episode=event.incident_key))
            admissions.append(study.admit("fixture-adjudicator", event, time, attack_adjudicated=True))
            assert not study.admit("fixture-adjudicator", replace(event, incident_key=f"relay-{i}"), time,
                                   attack_adjudicated=True)
        study.accrue({"west": 24}, time+5., 5., coverage=known if coverage_present else {})
    study.publish(20.)
    fresh = study.results["west"]
    study.accrue({"west": 24}, 30., 10.)
    study.publish(30.)
    return dict(fixture_events=fixtures, admissions=admissions, fresh=asdict(fresh), stale=asdict(study.results["west"]))


def run():
    sim = SimEngine(application_settings=ApplicationSettings())
    sim.set_config({"loss_probability": 0})
    claim = issue_claim(sim)
    cases, rows = witness_cases(), []
    cpu = process_time()
    for name, (fixture, domains) in cases.items():
        compute, guard = [], []
        for _ in range(64):
            start = perf_counter_ns()
            result, baseline = assess(claim, fixture.matches, fixture.annotations, "grouped")
            ready = perf_counter_ns()
            guarded = dependency_gate(result, domains)
            done = perf_counter_ns()
            compute.append(ready-start)
            guard.append(done-ready)
        rows.append(dict(fixture=name, offline_truth=fixture.truth_present, groups=result.counts.groups,
                         distinct_roots=result.counts.distinct_roots, baseline=baseline, experimental=guarded,
                         assessment_us=percentiles(compute), gate_us=percentiles(guard)))
    cpu = process_time()-cpu
    fixture, domains = cases["false_hidden_coordination"]
    result, _ = assess(claim, fixture.matches, fixture.annotations, "grouped")
    gc.collect()
    tracemalloc.start()
    try:
        dependency_gate(result, domains)
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    start = process_time()
    regional = {f"{'covered' if coverage else 'unknown'}_{'recurrence' if events else 'zero'}":
                regional_case(coverage, events) for coverage in (True, False) for events in (True, False)}
    return dict(schema="marsnet.stage6.dependency-exploration.v1", held_out="NOT_RUN", result_packets=0,
                native_network_measured=False, source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                rows=rows, witness_cpu_seconds=cpu, gate_memory=dict(peak_bytes=peak, retained_bytes=retained),
                regional=regional, regional_cpu_seconds=process_time()-start)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Select an unused experiment output path")
    report = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, separators=(",", ":"), sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(args.output)
