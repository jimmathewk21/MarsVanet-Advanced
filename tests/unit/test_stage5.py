from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from backend.api.stage5 import capture, view
from backend.core.engine import SimEngine
from backend.security.stage5.evidence import Channel, Evidence, Observation, Settings, Statistics, behavior
from backend.security.stage5.identity import Identity, IdentityHistory, Pose
from backend.security.stage5.models import Models, load_models
from backend.security.stage5.region import Incident, Regions
from backend.storage.trust_profiles import FALLBACK
from learning.stage5 import SCHEMA, fit_target, publish, split_dataset
from research.synthetic_m4.scenarios import begin_scenario
from tests.unit.test_m4_live_verification import make_live


class Stage5Tests(TestCase):
    def test_distinct_evidence_confidence_decay_and_recurrence(self):
        settings = Settings(minimum_support=2, confidence_gain=.2)
        evidence = Evidence(settings)
        for i in range(12):
            now = (i+1)*.5
            sample = Observation(now, now, i%3 == 0, .35, None if i == 0 else 1,
                                 Channel.ROUTINE, "fixture")
            self.assertTrue(evidence.observe(sample, settings))
            long, short = evidence.statistics(now, settings)
            evidence.update_confidence(sample, settings, 5, short)
            self.assertFalse(evidence.observe(sample, settings))
            self.assertLessEqual(evidence.confidence, evidence.effective/(evidence.effective+5))
        before = evidence.confidence
        self.assertAlmostEqual(evidence.aged(6+evidence.half_life)[0], before/2)
        self.assertIsNone(evidence.statistics(500, settings)[0].valid)
        self.assertEqual(evidence.count, 12)
        recurrence = Statistics(12., .9, .8, .1, .3, .6, .02)
        self.assertLess(behavior(recurrence, settings, method="combined"), 0)
        self.assertEqual(behavior(recurrence, settings), 0)
        self.assertIsNone(behavior(replace(recurrence, coverage=None), settings))
        with self.assertRaises(ValueError):
            Settings(behavior_weights=(.1, .1, .1))

    def test_incidents_are_scoped_delayed_and_deduplicated(self):
        settings = Settings(region_interval=1, incident_delay=2)
        regions = Regions(settings, (("adjudicator", "west"),))
        roots = (("src1", "root1", "group1"), ("src2", "root2", "group2"))
        event = Incident("west", "incident1", 1., .6, roots, "independent-review")
        regions.accrue({"west": 6}, 1., 1.)
        self.assertFalse(regions.admit("other", event, 1.))
        self.assertFalse(regions.admit("adjudicator", replace(event, region="east"), 1.))
        self.assertTrue(regions.admit("adjudicator", event, 1.))
        self.assertFalse(regions.admit("adjudicator", replace(event, incident_key="replay"), 1.))
        regions.publish(1.)
        self.assertIsNone(regions.published("west").rate_per_1000_hours)
        regions.accrue({"west": 20}, 3., 2.)
        regions.publish(3.)
        pub = regions.published("west")
        self.assertAlmostEqual(pub.incident_weight, .6*2**(-2/settings.region_half_life))
        self.assertAlmostEqual(pub.rate_per_1000_hours, 1000*pub.incident_weight/pub.exposure_hours)
        self.assertEqual(pub.status, "MODEL_UNAVAILABLE")
        with self.assertRaises(ValueError):
            replace(event, independent_roots=(roots[0], ("src2", "root2", "group1")))

    def test_identity_continuity_ages_exact_bound_identity_only(self):
        history = IdentityHistory(120)
        pose = Pose(0, 0, 10, 0)
        history.remember("V01", Identity(0., "address", pose, .27, .5, 12., 5., 0.))
        other, reason = history.restore("V02", "new", Pose(10, 0, 10, 0), 1, 8, 10)
        self.assertIsNone(other)
        self.assertEqual(reason, "POSSIBLE_CONTINUITY_NO_TRANSFER")
        restored, reason = history.restore("V01", "address", Pose(50, 0, 10, 0), 5, 8, 10)
        self.assertEqual(restored, (.27, .25, 6., 0.))
        self.assertEqual(reason, "RESTORED_MODELED_ID")
        self.assertIsNone(history.restore("V01", "address", Pose(900, 0, 10, 0), 1, 8, 10)[0])

    def test_advisory_runtime_preserves_legacy_and_adaptive_replays(self):
        for mode in ("legacy", "adaptive"):
            with self.subTest(mode=mode):
                original = SimEngine(seed=14)
                experiment = SimEngine(seed=14, stage5_settings=Settings())
                for sim in (original, experiment):
                    sim.set_config({"trust_mode": mode, "loss_probability": 0})
                    sim.set_scenario("combined")
                    for _ in range(100):
                        sim.step(.1)
                self.assertEqual(original.status(), experiment.status())
                self.assertEqual(original.simulation_report(), experiment.simulation_report())
                self.assertEqual(original.rng.getstate(), experiment.rng.getstate())
                self.assertEqual(original.visual_rng.getstate(), experiment.visual_rng.getstate())
                subject = experiment.stage5.active["V01"]
                self.assertNotEqual(subject.snapshot.confidence, 0)
                self.assertEqual(experiment.stage5_component_result(subject.rsu, "V01"), subject.snapshot)
                self.assertIsNone(experiment.stage5_component_result("unrelated-rsu", "V01"))
                revision = experiment.stage5.revision
                self.assertEqual(view(capture(experiment, "V01")), view(capture(experiment, "V01")))
                self.assertEqual(experiment.stage5.revision, revision)
                experiment.reset()
                self.assertEqual(experiment.stage5.run, 1)
                self.assertEqual(experiment.stage5.active["V01"].snapshot.confidence, 0)

    def test_missing_anchor_duplicate_recovery_and_confidence_are_independent(self):
        sim = SimEngine(stage5_settings=Settings(k_min=5, k_max=5))
        sim.set_config({"trust_mode": "adaptive", "loss_probability": 0, "trust_recovery_seconds": 6.})
        subject = sim.stage5.active["V01"]
        for _ in range(55):
            sim.step(.1)
        candidate = subject.snapshot
        self.assertEqual(candidate.score, candidate.initial_score)
        self.assertGreater(candidate.confidence, 0)
        self.assertEqual(candidate.k, 5)
        v = sim.vehicles["V01"]
        payload = ('{"vehicle_id":"V01","timestamp":%s,"x":%s,"y":%s,"speed":12}'
                   % (subject.routine.stamp, v.x, v.y)).encode()
        self.assertIsNone(sim.receive_safety_message(v.id, payload))
        self.assertIs(subject.snapshot, candidate)
        for _ in range(25):
            sim.step(.1)
        self.assertGreater(subject.snapshot.score, candidate.initial_score)
        score = subject.snapshot.score
        sim.set_config({"position_tolerance_m": 12})
        self.assertEqual(subject.snapshot.score, score)
        self.assertEqual(subject.snapshot.confidence, 0.)

    def test_m4_channel_counts_leave_candidate_reputation_unchanged(self):
        sim = make_live()
        sim.next_stage5_enabled = True
        sim.stage5_authorities = (("adjudicator", "west"), ("adjudicator", "east"))
        scenario = begin_scenario(sim, "active")
        for _ in range(20):
            sim.step(.1)
            scenario.advance(sim)
        self.assertEqual(sim.stage5.channel_outcomes[Channel.TARGETED], {"CORROBORATED": 1})
        self.assertEqual(sim.stage5.channel_outcomes[Channel.AUDIT], {})
        self.assertEqual(sim.stage5.active["V01"].snapshot.alpha, FALLBACK.alpha)
        outcome, = sim.live_verification_snapshot().recent_outcomes
        session_id = outcome.session.session_id
        self.assertFalse(sim.submit_stage5_m4_incident("unscoped", "fixture", session_id, .5))
        self.assertTrue(sim.submit_stage5_m4_incident("adjudicator", "fixture", session_id, .5))
        self.assertFalse(sim.submit_stage5_m4_incident("adjudicator", "new-key", session_id, .5))

    def test_bounded_model_publication_and_inference_use_supported_input(self):
        test_forest = {"features": ["long_stability", "routine_coverage", "valid_ratio"],
                       "ranges": [[0, 1], [0, 1], [0, 1]], "trees": [[[-1, .02, None, None]]]}
        with TemporaryDirectory() as folder:
            output = Path(folder)/"fixture.json"
            publish(output, {"beta": test_forest}, {"scope": "unit fixture, no fitted weights"})
            loaded = load_models(output)
            self.assertIsInstance(loaded, Models)
            self.assertIsNone(loaded.predict("beta", (1.1, 1, 1)))
            self.assertEqual(loaded.predict("beta", (1, 1, 1)), .02)
            self.assertIsNone(loaded.predict("alpha", (1., .1)))
            with self.assertRaises(ValueError):
                load_models(output, now=1.)
        sim = SimEngine(stage5_settings=Settings(region_interval=2), stage5_models=loaded)
        original = Models.predict
        blocked = Event()
        release = Event()

        def outside_lock(models, *args):
            self.assertFalse(sim.lock._is_owned())
            if not release.is_set():
                blocked.set()
                release.wait(timeout=3)
            return original(models, *args)
        with patch.object(Models, "predict", outside_lock):
            try:
                for _ in range(100):
                    sim.step(.1)
                    if sim.stage5.pending_inference is not None:
                        break
                self.assertTrue(blocked.wait(timeout=2))
                before = sim.totals["sent"]
                for _ in range(5):
                    sim.step(.1)
                self.assertGreater(sim.totals["sent"], before)
                self.assertFalse(sim.stage5.pending_inference.done())
            finally:
                release.set()
            sim.stage5.pending_inference.result(timeout=2)
            for _ in range(30):
                sim.step(.1)
        self.assertGreater(sim.stage5.beta_inferences, 0)
        self.assertLess(sim.stage5.beta_inferences, sum(s.routine.count for s in sim.stage5.active.values()))
        self.assertLessEqual(sim.stage5.active["V01"].snapshot.beta, .04)

    def test_offline_rejects_split_leakage_and_reports_unavailable(self):
        manifest = dict(schema=SCHEMA, independent_label_source="test contract",
                        runs={part: {"split": part, "available_utc": index}
                              for index, part in enumerate(("train", "calibration", "test"))})
        rows = [dict(schema=SCHEMA, key=part, target="k", features={"long_stability": .5}, run=part,
                     seed=index, region=part) for index, part in enumerate(manifest["runs"])]
        dataset, groups, missing = split_dataset(rows, [], manifest, "k")
        self.assertEqual(missing, 3)
        result, model = fit_target(dataset, groups, "k", seed=14)
        self.assertIsNone(model)
        self.assertEqual(result["status"], "UNAVAILABLE_INSUFFICIENT_DATA")
        rows[2]["seed"] = rows[0]["seed"]
        with self.assertRaisesRegex(ValueError, "seed group"):
            split_dataset(rows, [], manifest, "k")
