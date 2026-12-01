from dataclasses import FrozenInstanceError, asdict, replace
import json
import unittest
from unittest.mock import patch

from backend.core.engine import SimEngine
from backend.security.m4.assessment import (ASSESSMENT_SCHEMA, BehavioralTrust, CorroborationSettings, DecisionGates,
                                           Disposition, LineageKind, LineageLink, Method)
from backend.security.m4.claims import COLLISION, Provenance
from backend.security.m4.collection import CollectionSettings
from backend.security.m4.corroboration import assess_claim, freshness
from backend.security.m4.ingress import ApplicationSettings
from backend.security.m4.observation_store import EvidenceMatches
from backend.security.m4.observations import OBSERVATION_SCHEMA, Capture, CaptureKey, Coverage, Observation, Reading
from backend.security.m4.transport import encode_wire
from research.synthetic_m4.environment import ObstructionEvent, SyntheticEnvironment
from tests.unit.test_m4_evidence_collection import AREA, OBSTRUCTION, issue_claim, make_sensor

DIAGNOSTIC = CorroborationSettings(version="diagnostic-v1", gates=None)


def sample(source, reading=Reading.OBSTRUCTION, quality=.9, *, ordinal=1, episode=1, observed=0,
           captured=0, expiry=12, area=AREA, extent=OBSTRUCTION):
    root = CaptureKey(0, source, episode, f"r{ordinal}")
    coverage = Coverage(area, (0., 25., 0.), observed, observed, reading is not Reading.HEARSAY)
    measured = extent if reading is Reading.OBSTRUCTION else None
    capture = Capture(OBSERVATION_SCHEMA, root, f"o{ordinal}", "synthetic-forward-v1", COLLISION,
                      coverage, captured, captured, expiry, reading, measured, quality, 0.)
    return Observation(capture, Provenance(source, episode, "RSU-1", captured))


def behavioral(observation, reputation=1., confidence=1., at=0.):
    key = observation.capture.key
    return BehavioralTrust(key.run_id, key.source_id, key.episode, "adaptive", reputation, confidence, at,
                           "m3:adaptive-example")


class CorroborationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sim = SimEngine(application_settings=ApplicationSettings())
        sim.set_config({"loss_probability": 0})
        cls.claim = issue_claim(sim)
        cls.accusation = issue_claim(sim, claim_id="accusation", semantic="accusation")

    def assess(self, *observations, now=0, claim=None, **kwargs):
        return assess_claim(claim or self.claim, EvidenceMatches(observations), now, **kwargs)

    def test_multiple_supporting_and_checked_clear_observations(self):
        for reading, score, disposition in ((Reading.OBSTRUCTION, 1., Disposition.CORROBORATED),
                                            (Reading.CHECKED_CLEAR, -1., Disposition.CONTRADICTED)):
            with self.subTest(reading=reading):
                records = sample("V02", reading, .9), sample("V03", reading, .8)
                trusts = behavioral(records[0], .8, .75), behavioral(records[1], .6, .5)
                for method, strength in ((Method.UNWEIGHTED, 2), (Method.REPUTATION, .78), (Method.GROUPED, 1.7)):
                    result = self.assess(*records, method=method, trust=trusts)
                    d = result.diagnostics
                    self.assertEqual((result.schema, result.disposition, result.result.direction),
                                     (ASSESSMENT_SCHEMA, disposition, score))
                    self.assertAlmostEqual(result.result.strength, strength)
                    self.assertAlmostEqual(d.strength, 1.7)
                    self.assertAlmostEqual(d.effective_groups, 1.7**2 / (.9**2 + .8**2))
                    self.assertAlmostEqual(d.largest_weight_share, .9 / 1.7)
                    self.assertEqual(d.leave_one_out, (score, score))
                    self.assertEqual((d.conflict, d.full_coverage_groups), (0., 2))
                    self.assertAlmostEqual(d.positive_mass if score > 0 else d.negative_mass, 1.7)
                    self.assertTrue(all(gate.passed for gate in result.gates))

    def test_one_strong_group_and_weak_unanimous_groups_are_insufficient(self):
        one = self.assess(sample("V02", quality=1.))
        self.assertEqual(one.result.direction, 1.)
        self.assertEqual(one.disposition, Disposition.INSUFFICIENT)
        self.assertIsNone(one.diagnostics.leave_one_out)
        self.assertIn("MIN_DISTINCT_GROUPS", one.reasons)
        weak = self.assess(sample("V02", quality=.2), sample("V03", quality=.2))
        self.assertEqual(weak.result.direction, 1.)
        self.assertEqual(weak.diagnostics.strength, .4)
        self.assertEqual(weak.disposition, Disposition.INSUFFICIENT)
        self.assertIn("MIN_USABLE_STRENGTH", weak.reasons)

    def test_equally_and_unequally_weighted_conflict_precedes_insufficiency(self):
        for a, b, direction, conflict in ((.4, .4, 0, 1), (.9, .3, .5, .5)):
            with self.subTest(a=a, b=b):
                result = self.assess(sample("V02", quality=a), sample("V03", Reading.CHECKED_CLEAR, b))
                self.assertAlmostEqual(result.result.direction, direction)
                self.assertAlmostEqual(result.diagnostics.conflict, conflict)
                self.assertEqual(result.diagnostics.leave_one_out, (-1, 1))
                self.assertEqual(result.disposition, Disposition.CONFLICT)
                self.assertIn("ACCEPTABLE_CONFLICT", result.reasons)

    def test_duplicate_relays_preserve_one_root_and_never_add_weight(self):
        direct = sample("V02")
        relays = (Provenance("V03", 2, "RSU-2", 0), Provenance("V04", 3, "RSU-2", 0))
        with_relay = tuple(replace(direct, relays=relays[:n]) for n in (1, 2))
        result = self.assess(direct, *with_relay, method=Method.UNWEIGHTED)
        self.assertEqual(result.result.strength, 1.)
        self.assertEqual((result.counts.raw, result.counts.eligible, result.counts.distinct_roots), (3, 1, 1))
        self.assertEqual(result.counts.exclusions, (("DUPLICATE_ROOT", 2),))
        self.assertEqual(result.evidence[0].observation.relays, relays)
        self.assertEqual(result.groups[0].grouping_reasons, ("CAPTURE_ROOT", "RELAYS_PRESERVED"))
        self.assertEqual(result.disposition, Disposition.INSUFFICIENT)

    def test_repeated_source_is_bounded_across_episodes_and_representation_ignores_sign(self):
        lower = sample("V02", quality=.6, ordinal=2)
        highest = sample("V02", Reading.CHECKED_CLEAR, .9, episode=2)
        result = self.assess(lower, highest)
        self.assertEqual(result.counts.eligible, 2)
        group, = result.groups
        self.assertEqual(group.representative, highest.capture.key)
        self.assertIn("REPEATED_SOURCE", group.grouping_reasons)
        self.assertTrue(group.disputed)
        self.assertEqual(group.weight, 0.)
        self.assertEqual(result.disposition, Disposition.CONFLICT)
        self.assertIn("MIN_DISTINCT_GROUPS", result.reasons)
        repeated = self.assess(lower, replace(highest,
                               capture=replace(highest.capture, reading=Reading.OBSTRUCTION, measured_scope=OBSTRUCTION)))
        self.assertEqual(repeated.result.strength, .9)
        self.assertEqual(repeated.disposition, Disposition.INSUFFICIENT)
        # With equal V*F, the more recent capture wins regardless of polarity.
        new = sample("V02", Reading.CHECKED_CLEAR, .8, ordinal=3, captured=1., expiry=11.)
        old = sample("V02", quality=1., captured=0., expiry=30.)
        tied = self.assess(old, new, now=1, settings=replace(DIAGNOSTIC, freshness_horizon=5.))
        self.assertEqual(tied.groups[0].representative, new.capture.key)

    def test_shared_lineage_is_transitive_and_limits_coordinated_false_corroboration(self):
        false_reports = tuple(sample(f"V0{i}") for i in (2, 3, 4))
        clear = sample("V05", Reading.CHECKED_CLEAR, .8)
        rows = (*false_reports, clear)
        roots = tuple(row.capture.key for row in false_reports)
        links = (LineageLink(roots[0], LineageKind.CAPTURE_CHAIN, "upstream"),
                 LineageLink(roots[1], LineageKind.CAPTURE_CHAIN, "upstream"),
                 LineageLink(roots[1], LineageKind.SENSOR_INSTALLATION, "shared-installation"),
                 LineageLink(roots[2], LineageKind.SENSOR_INSTALLATION, "shared-installation"))
        trust = tuple(behavioral(row) for row in rows)
        expectations = ((Method.UNWEIGHTED, .5), (Method.REPUTATION, (2.7 - .8) / (2.7 + .8)),
                        (Method.GROUPED, (.9 - .8) / (.9 + .8)))
        for method, score in expectations:
            result = self.assess(*rows, lineage=links, trust=trust, method=method)
            self.assertAlmostEqual(result.result.direction, score)
            self.assertEqual(result.disposition, Disposition.CONFLICT)
            self.assertEqual(result.groups[0].roots, roots)
            self.assertIn("SHARED_CAPTURE_LINEAGE", result.groups[0].grouping_reasons)
            self.assertIn("SHARED_SENSOR_INSTALLATION", result.groups[0].grouping_reasons)
        conflicting_labels = (*links, LineageLink(roots[0], LineageKind.CAPTURE_CHAIN, "contradictory"))
        self.assertEqual(self.assess(*rows, lineage=conflicting_labels).reasons, ("INVALID_PROVENANCE_INPUT",))

    def test_apparently_independent_false_witnesses_remain_a_failure_case(self):
        rows = sample("V02"), sample("V03")
        # Both false reports have plausible separate provenance. The private fixture
        # label is deliberately never provided to the assessor.
        self.assertEqual(rows[0].capture.sensor_id, rows[1].capture.sensor_id)
        for method in Method:
            result = self.assess(*rows, method=method, trust=tuple(behavioral(row) for row in rows))
            self.assertEqual(result.counts.groups, 2)
            self.assertEqual(result.disposition, Disposition.CORROBORATED)

    def test_known_claimant_capture_lineage_cannot_become_independent_by_reencoding(self):
        other, independent = sample("V02"), sample("V03")
        claimant = sample("V01")
        links = tuple(LineageLink(row.capture.key, LineageKind.CAPTURE_CHAIN, "claimant-upstream")
                      for row in (claimant, other))
        result = self.assess(other, independent, method=Method.UNWEIGHTED, lineage=links)
        self.assertEqual(result.counts.exclusions, (("DEPENDENT_ON_CLAIMANT", 1),))
        self.assertEqual(result.counts.groups, 1)
        self.assertEqual(result.disposition, Disposition.INSUFFICIENT)

    def test_legacy_missing_stale_and_future_confidence_do_not_get_substitutes(self):
        a, b = sample("V02"), sample("V03")
        legacy = replace(behavioral(a), mode="legacy", confidence=None, provenance="m3:legacy-example")
        result = self.assess(a, b, method=Method.REPUTATION, trust=(legacy, behavioral(b)))
        self.assertEqual(result.disposition, Disposition.NON_ASSESSABLE)
        self.assertIsNone(result.result.direction)
        self.assertIsNone(result.result.strength)
        self.assertEqual(result.result.unavailable_reasons, ("ADAPTIVE_CONFIDENCE_UNAVAILABLE",))
        self.assertEqual(result.result.votes[0].trust, legacy)
        self.assertAlmostEqual(result.diagnostics.strength, 1.8)
        self.assertIn("TRUST_UNAVAILABLE", self.assess(a, b, method=Method.REPUTATION).reasons)
        for now, sampled in ((1, 3), (2, 0)):
            result = self.assess(a, b, method=Method.REPUTATION, now=now, trust=(behavioral(a, at=sampled), behavioral(b)),
                                 settings=replace(DIAGNOSTIC, trust_max_age=1.))
            self.assertIn("TRUST_OUTSIDE_TIME_WINDOW", result.reasons)

    def test_unknown_ambiguous_expired_and_ineligible_observations_are_explained(self):
        records = (sample("V02", expiry=.5), sample("V03", Reading.UNKNOWN), sample("V04", Reading.HEARSAY),
                   sample("V01"), sample("V05", Reading.CHECKED_CLEAR, observed=.75, captured=.75))
        ambiguous = sample("V06")
        matches = EvidenceMatches(records, (ambiguous,))
        result = assess_claim(self.claim, matches, 1.)
        self.assertEqual(result.counts.eligible, 0)
        self.assertEqual(result.counts.unknown, 2)
        self.assertEqual(result.counts.excluded, 6)
        self.assertEqual(dict(result.counts.exclusions), {"AMBIGUOUS_MATCH": 1, "CLAIMANT_ORIGIN": 1, "HEARSAY": 1,
                         "OBSERVATION_EXPIRED": 1, "OUTSIDE_SCOPE": 1, "UNKNOWN_READING": 1})
        self.assertIsNone(result.result.direction)
        expired = assess_claim(self.claim, matches, self.claim.content.expires_at)
        self.assertEqual((expired.disposition, expired.reasons), (Disposition.NON_ASSESSABLE, ("CLAIM_EXPIRED",)))

    def test_high_reputation_claimant_is_excluded_and_accusation_lacks_attribution(self):
        claimant = sample("V01")
        a, b = sample("V02", Reading.CHECKED_CLEAR), sample("V03", Reading.CHECKED_CLEAR)
        result = self.assess(claimant, a, b, method=Method.REPUTATION,
                             trust=(behavioral(claimant), behavioral(a), behavioral(b)))
        self.assertEqual(result.disposition, Disposition.CONTRADICTED)
        self.assertEqual(result.counts.exclusions, (("CLAIMANT_ORIGIN", 1),))
        accusation = self.assess(a, b, claim=self.accusation)
        self.assertEqual(accusation.disposition, Disposition.INSUFFICIENT)
        self.assertEqual(accusation.counts.exclusions, (("SUBJECT_ATTRIBUTION_UNAVAILABLE", 2),))

    def test_removing_one_group_can_reverse_direction_and_fail_stability(self):
        rows = sample("V02", quality=.9), sample("V03", Reading.CHECKED_CLEAR, .75), sample("V04", quality=.7)
        result = self.assess(*rows)
        self.assertAlmostEqual(result.result.direction, (.9 + .7 - .75) / 2.35)
        self.assertAlmostEqual(result.diagnostics.leave_one_out[0], (.7 - .75) / 1.45)
        self.assertEqual(result.diagnostics.leave_one_out[1], 1.)
        self.assertEqual(result.disposition, Disposition.CONFLICT)
        lenient_conflict = CorroborationSettings(version="sensitivity-v1", gates=DecisionGates(max_conflict=.7,
                                                min_direction=.3, min_stability=0))
        changed = self.assess(*rows, settings=lenient_conflict)
        self.assertEqual(changed.disposition, Disposition.UNSTABLE)
        self.assertEqual(changed.reasons, ("DIRECTIONAL_STABILITY",))

    def test_threshold_sensitivity_and_required_full_coverage(self):
        weak = sample("V02", quality=.45), sample("V03", quality=.45)
        loose = CorroborationSettings(version="strength-sensitivity", gates=DecisionGates(min_strength=.8))
        original = self.assess(*weak)
        changed = self.assess(*weak, settings=loose)
        self.assertEqual(original.result, changed.result)
        self.assertEqual(original.disposition, Disposition.INSUFFICIENT)
        self.assertEqual(changed.disposition, Disposition.CORROBORATED)
        conflict = (sample("V02", quality=.9), sample("V03", quality=.8), sample("V04", Reading.CHECKED_CLEAR, .2))
        strict = CorroborationSettings(version="conflict-sensitivity", gates=DecisionGates(max_conflict=.20))
        self.assertEqual(self.assess(*conflict).disposition, Disposition.CORROBORATED)
        self.assertEqual(self.assess(*conflict, settings=strict).disposition, Disposition.CONFLICT)
        narrow = replace(AREA, bounds=(12., 21., 20., 27.))
        incomplete = self.assess(sample("V02", area=narrow), sample("V03", area=narrow))
        self.assertEqual(incomplete.disposition, Disposition.INSUFFICIENT)
        self.assertEqual(incomplete.reasons, ("MIN_FULL_COVERAGE",))
        self.assertEqual(incomplete.diagnostics.partial_coverage_groups, 2)
        diagnostic = self.assess(*conflict, settings=DIAGNOSTIC)
        self.assertEqual(diagnostic.gates, ())
        self.assertEqual(diagnostic.disposition, Disposition.DIAGNOSTIC_ONLY)

    def test_reversing_the_predicate_reverses_signs_and_ambiguous_clearance_stays_excluded(self):
        clear_claim = replace(self.claim, content=replace(self.claim.content,
                              values=replace(self.claim.content.values, blocked=False)))
        rows = sample("V02", Reading.CHECKED_CLEAR), sample("V03", Reading.CHECKED_CLEAR)
        self.assertEqual(self.assess(*rows, claim=clear_claim).disposition, Disposition.CORROBORATED)
        uncertain = replace(self.claim, content=replace(self.claim.content, time_uncertainty=.25))
        result = self.assess(*rows, claim=uncertain, now=.25)
        self.assertEqual(result.counts.exclusions, (("AMBIGUOUS_MATCH", 2),))
        self.assertIsNone(result.diagnostics.conflict)

    def test_freshness_zero_weights_and_small_weights_stay_bounded(self):
        row = sample("V02", expiry=8.)
        self.assertEqual(freshness(row.capture, 0, 12), 1.)
        self.assertEqual(freshness(row.capture, 2, 12), .75)
        self.assertEqual(freshness(row.capture, 5, 5), 0.)
        zero = self.assess(sample("V02", quality=0), sample("V03", Reading.CHECKED_CLEAR, 0))
        self.assertEqual((zero.result.direction, zero.result.strength), (None, 0.0))
        self.assertIsNone(zero.diagnostics.effective_groups)
        self.assertIsNone(zero.diagnostics.largest_weight_share)
        self.assertIsNone(zero.diagnostics.conflict)
        self.assertIsNone(zero.diagnostics.leave_one_out)
        tiny = self.assess(sample("V02", quality=1), sample("V03", Reading.CHECKED_CLEAR, 5e-324))
        self.assertEqual(tiny.diagnostics.leave_one_out, (-1., 1.))
        for method in Method:
            empty = self.assess(method=method)
            self.assertIsNone(empty.result.direction)
            self.assertEqual(empty.disposition, Disposition.INSUFFICIENT)

    def test_non_finite_invalid_and_conflicting_root_inputs_are_rejected(self):
        row = sample("V02")
        for bad in (float("nan"), float("inf"), -1, True):
            with self.subTest(bad=bad):
                result = self.assess(replace(row, capture=replace(row.capture, quality=bad)))
                self.assertEqual(result.counts.exclusions, (("INVALID_OBSERVATION", 1),))
                json.dumps(asdict(result), allow_nan=False)
        with self.assertRaises(ValueError):
            self.assess(now=float("nan"))
        with self.assertRaises(ValueError):
            DecisionGates(min_groups=1)
        with self.assertRaises(ValueError):
            behavioral(row, confidence=float("inf"))
        alter = replace(row, capture=replace(row.capture, quality=.3))
        self.assertEqual(self.assess(row, alter).counts.exclusions, (("CONFLICTING_ROOT", 2),))
        bad_claim = replace(self.claim, content=replace(self.claim.content, expires_at=float("nan")))
        self.assertEqual(self.assess(claim=bad_claim).reasons, ("INVALID_DELIVERED_CLAIM",))

    def test_bound_determinism_immutable_inputs_and_no_retrospective_truth(self):
        rows = tuple(sample(f"source-{index % 12:02}", ordinal=index) for index in range(128))
        first = self.assess(*rows)
        self.assertEqual(first, self.assess(*reversed(rows)))
        self.assertEqual((first.counts.raw, first.counts.eligible, first.counts.groups), (128, 128, 12))
        self.assertEqual(self.assess(*rows, rows[0]).reasons, ("INPUT_CAPACITY",))
        with self.assertRaises(FrozenInstanceError):
            first.disposition = Disposition.CONFLICT

        def live_snapshot(hidden_label):
            sim = SimEngine(application_settings=ApplicationSettings(), collection_settings=CollectionSettings())
            sim.set_config({"loss_probability": 0})
            sensor = make_sensor((ObstructionEvent(hidden_label, OBSTRUCTION, 0, 2),))
            for source in ("V02", "V03"):
                capture = sensor.sample(sim.sensor_pose(source), AREA)
                self.assertEqual(sim.retain_sensor_capture(capture), "accepted")
                self.assertEqual(sim.send_observation(source, sim.vehicles[source].rsu, encode_wire(capture)).status,
                                 "accepted")
            claim = issue_claim(sim)
            return claim, sim.passive_evidence(claim.key), sim.t

        old, renamed = live_snapshot("hidden-A"), live_snapshot("hidden-B")
        self.assertEqual(old, renamed)
        with patch.object(SyntheticEnvironment, "visible_extents", side_effect=AssertionError("Truth read")):
            a, b = assess_claim(*old), assess_claim(*renamed)
        self.assertEqual(a, b)
        self.assertEqual(a.disposition, Disposition.CORROBORATED)
