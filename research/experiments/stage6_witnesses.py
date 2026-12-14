"""Offline M4 evidence-independence controls and narrow safeguard experiments."""
import argparse
from dataclasses import dataclass, replace
import gc
from hashlib import sha256
import json
from pathlib import Path
import platform
from time import perf_counter_ns, process_time
import tracemalloc

from backend.core.engine import SimEngine
from backend.security.m4.assessment import CorroborationSettings, DecisionGates, Disposition, LineageKind, LineageLink, Method
from backend.security.m4.claims import Provenance
from backend.security.m4.corroboration import assess_claim
from backend.security.m4.ingress import ApplicationSettings
from backend.security.m4.observation_store import EvidenceMatches
from backend.security.m4.observations import Reading
from scripts.benchmark_stage5 import percentiles
from tests.unit.test_m4_corroboration import behavioral, sample
from tests.unit.test_m4_evidence_collection import issue_claim

DECISIVE = {Disposition.CORROBORATED, Disposition.CONTRADICTED}
MODES = ("unweighted", "trust_high", "trust_low", "grouped", "quorum_three", "attested_installations")


@dataclass(frozen=True, slots=True)
class Fixture:
    truth_present: bool
    matches: EvidenceMatches
    annotations: tuple


def build_cases():
    two = tuple(sample(f"V0{i}") for i in (2, 3))
    three = (*two, sample("V04"))

    def annotations(rows, shared=False):
        return tuple(LineageLink(row.capture.key, LineageKind.SENSOR_INSTALLATION,
                                 "shared-installation" if shared else f"installation-{i}")
                     for i, row in enumerate(rows))

    both = annotations(two)
    all_three = annotations(three)
    shared = (*annotations(two, shared=True),
              *(LineageLink(row.capture.key, LineageKind.CAPTURE_CHAIN, "shared-capture") for row in two))
    duplicate = replace(two[0], relays=(Provenance("V03", 2, "RSU-2", 0.),))
    opposed = (two[0], sample("V03", Reading.CHECKED_CLEAR))
    return {
        "true_two_attested": Fixture(True, EvidenceMatches(two), both),
        "true_three_attested": Fixture(True, EvidenceMatches(three), all_three),
        "true_two_unannotated": Fixture(True, EvidenceMatches(two), ()),
        "false_pair_unlinked": Fixture(False, EvidenceMatches(two), ()),
        "false_pair_shared": Fixture(False, EvidenceMatches(two), shared),
        "false_relays_of_one_capture": Fixture(False, EvidenceMatches((two[0], duplicate)), ()),
        "false_three_unlinked": Fixture(False, EvidenceMatches(three), ()),
        "false_three_separate_installations": Fixture(False, EvidenceMatches(three), all_three),
        "false_with_conflict": Fixture(False, EvidenceMatches(opposed), both),
    }


def installation_gate(assessment):
    if assessment.disposition not in DECISIVE:
        return assessment.disposition.value
    direction = 1 if assessment.disposition is Disposition.CORROBORATED else -1
    installations = {
        link.lineage_id
        for group in assessment.groups
        if group.direction == direction and group.full_coverage and not group.disputed and group.weight > 0
        for link in group.lineage
        if link.root == group.representative and link.kind is LineageKind.SENSOR_INSTALLATION
    }
    return assessment.disposition.value if len(installations) >= 2 else "WITHHELD_UNATTESTED"


def assess(claim, matches, annotations, mode):
    method, trust = Method.GROUPED, ()
    settings = CorroborationSettings()
    if mode == "unweighted":
        method = Method.UNWEIGHTED
    elif mode in ("trust_high", "trust_low"):
        method = Method.REPUTATION
        reputation, confidence = (.95, .95) if mode == "trust_high" else (.2, .4)
        trust = tuple({row.capture.key.source_id: behavioral(row, reputation, confidence)
                       for row in matches.usable}.values())
    elif mode == "quorum_three":
        settings = replace(settings, gates=DecisionGates(min_groups=3))
    result = assess_claim(claim, matches, 0., method=method, trust=trust, settings=settings, lineage=annotations)
    outcome = installation_gate(result) if mode == "attested_installations" else result.disposition.value
    return result, outcome


def run():
    sim = SimEngine(application_settings=ApplicationSettings())
    sim.set_config({"loss_probability": 0})
    claim = issue_claim(sim)
    cases, rows = build_cases(), []
    for name, fixture in cases.items():
        for mode in MODES:
            measurements = []
            start_cpu = process_time()
            for _ in range(64):
                begin = perf_counter_ns()
                result, outcome = assess(claim, fixture.matches, fixture.annotations, mode)
                measurements.append(perf_counter_ns()-begin)
            rows.append(dict(fixture=name, truth_present=fixture.truth_present, mode=mode, outcome=outcome,
                             baseline_disposition=result.disposition.value, groups=result.counts.groups,
                             roots=result.counts.distinct_roots, eligible=result.counts.eligible,
                             reasons=result.reasons, strength=result.result.strength if result.result else None,
                             process_cpu_seconds=round(process_time()-start_cpu, 6),
                             assessment_us=percentiles(measurements)))
    selected = cases["false_three_separate_installations"]
    gc.collect()
    tracemalloc.start()
    try:
        assess(claim, selected.matches, selected.annotations, "attested_installations")
        gc.collect()
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return dict(schema="marsnet.stage6.m4-witnesses.v1", source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                platform=platform.platform(), python=platform.python_version(), held_out="NOT_RUN",
                native_network_measured=False, result_packets=0, rows=rows,
                traced_assessment=dict(peak_bytes=peak, retained_bytes=retained))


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
