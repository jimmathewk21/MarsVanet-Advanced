"""Opt-in headless checks against installed SUMO; no archived inputs are changed.

Run with RUN_NATIVE_SUMO=1 and the Python used by VisualUnified.
"""
import math
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from backend.core.engine import SimEngine
from backend.core.handover import Completion, HandoverController
from backend.mobility.sumo import build_sumo, find_program
from backend.security.m4.collection import CollectionSettings
from backend.api.m4_dashboard import capture_dashboard, dashboard_view
from backend.security.m4.ingress import ApplicationSettings
from backend.security.m4.transport import encode_wire
from backend.security.stage5.evidence import Channel
from tests.unit.test_m4_evidence_collection import AREA, OBSTRUCTION, issue_claim, make_sensor, query_for
from tests.unit.test_m4_live_verification import capture_from, deliver_claim, grant, make_live
from tests.unit.test_m4_messages import message, wire
from research.synthetic_m4.environment import ObstructionEvent
from research.synthetic_m4.scenarios import begin_scenario


@unittest.skipUnless(os.environ.get('RUN_NATIVE_SUMO') == '1', 'native SUMO is opt-in')
class NativeSumoIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not find_program('sumo') or not find_program('netconvert'):
            raise unittest.SkipTest('SUMO or netconvert unavailable')
        cls.folder = tempfile.TemporaryDirectory(prefix='marsnet-sumo-test-')
        cls.cfg = build_sumo(Path(cls.folder.name))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_m4_dashboard_projects_native_scenario_and_clears_provider_generation(self):
        sim = make_live()
        sim.next_stage5_enabled = True
        with patch('backend.mobility.sumo.build_sumo', return_value=self.cfg):
            sim.set_mobility_mode('sumo')
            try:
                scenario = begin_scenario(sim, 'active')
                for _ in range(120):
                    sim.step(.1)
                    scenario.advance(sim)
                    if sim.live_verification_snapshot().recent_outcomes:
                        break
                outcome, = sim.live_verification_snapshot().recent_outcomes
                self.assertEqual(outcome.disposition, 'CORROBORATED')
                self.assertEqual(len(outcome.session.queries), 1)
                source = outcome.session.claim_key.source_id
                current = dashboard_view(capture_dashboard(sim, source))
                self.assertEqual(current['body']['assessment']['counts']['eligible'], 2)
                before = sim.live_verification_snapshot()
                self.assertNotIn('body', dashboard_view(capture_dashboard(sim, source), current['token']))
                self.assertEqual(sim.live_verification_snapshot(), before)
                self.assertIsNotNone(sim.stage5_component_result(sim.vehicles[source].rsu, source))
                self.assertEqual(sim.stage5.channel_outcomes[Channel.TARGETED], {"CORROBORATED": 1})
                sim.set_mobility_mode('builtin')
                cleared = dashboard_view(capture_dashboard(sim, source), current['token'])
                self.assertGreater(cleared['generation'], current['generation'])
                self.assertEqual(cleared['body']['outcomes'], [])
                self.assertEqual(sim.stage5.run, cleared['generation'])
                self.assertFalse(any(sim.stage5.channel_outcomes.values()))
            finally:
                if sim.sumo_bridge:
                    sim.sumo_bridge.close()

    def test_application_claims_follow_native_presence_and_reconnect(self):
        sim = SimEngine(application_settings=ApplicationSettings())
        sim.set_config({"loss_probability": 0})
        with patch('backend.mobility.sumo.build_sumo', return_value=self.cfg):
            sim.set_mobility_mode('sumo')
            try:
                self.assertIsNone(sim.application_episode('V01'))
                for _ in range(240):
                    sim.step(.1)
                    source = next((v for v in sim.vehicles.values() if v.mobility_active and v.rsu), None)
                    if source is not None:
                        break
                self.assertIsNotNone(source)
                value = message(sim, source=source.id)
                claim = sim.send_application_message(source.id, source.rsu, wire(value)).claim
                self.assertIsNotNone(claim)
                paused_at = sim.t
                sim.sumo_bridge.close()
                sim.step(.1)
                self.assertFalse(sim.running)
                self.assertEqual(sim.t, paused_at)
                self.assertEqual(sim.send_application_message(source.id, source.rsu, wire(value)).status, 'paused')
                sim.set_mobility_mode('sumo')
                self.assertEqual(sim.application_episode(source.id), claim.key.episode)
                self.assertIs(sim.application_claim(claim.key), claim)
                sim.set_mobility_mode('builtin')
                self.assertIsNone(sim.application_claim(claim.key))
                self.assertEqual(sim.send_application_message(source.id, sim.vehicles[source.id].rsu,
                                                              wire(value)).status, 'wrong_run')
            finally:
                if sim.sumo_bridge:
                    sim.sumo_bridge.close()

    def test_hybrid_evidence_query_and_reply_survive_native_reconnect(self):
        sim = SimEngine(application_settings=ApplicationSettings(), collection_settings=CollectionSettings())
        sim.set_config({"loss_probability": 0})
        with patch('backend.mobility.sumo.build_sumo', return_value=self.cfg):
            sim.set_mobility_mode('sumo')
            try:
                self.assertIsNone(sim.sensor_pose('V01'))
                for _ in range(350):
                    sim.step(.1)
                    available = [v for v in sim.vehicles.values() if v.mobility_active and v.rsu]
                    if len(available) >= 2:
                        break
                self.assertGreaterEqual(len(available), 2)
                claimant, witness = available[:2]
                sensor = make_sensor((ObstructionEvent('native-truth', OBSTRUCTION, sim.t, sim.t + 2),))
                capture = sensor.sample(sim.sensor_pose(witness.id), AREA)
                self.assertEqual(sim.retain_sensor_capture(capture), 'accepted')
                claim = issue_claim(sim, claimant.id)
                query = query_for(sim, claim, witness.id)
                self.assertEqual(sim.send_witness_query(witness.rsu, claim.key, encode_wire(query)).status, 'delivered')
                sim.sumo_bridge.close()
                before = sim.t
                sim.step(.1)
                self.assertFalse(sim.running)
                self.assertAlmostEqual(sim.t, before, places=9)
                self.assertIsNone(sim.build_witness_reply(witness.id, query.query_id))
                sim.set_mobility_mode('sumo')
                self.assertEqual(sim.application_episode(witness.id), query.episode)
                self.assertEqual(sim.evidence_collection.query_state(query.query_id), 'outstanding')
                sim.set_running(True)
                reply = sim.build_witness_reply(witness.id, query.query_id)
                self.assertEqual(reply.observations, (capture,))
                self.assertEqual(sim.send_witness_reply(witness.id, witness.rsu, encode_wire(reply)).observations,
                                 ('accepted',))
                self.assertEqual(sim.passive_evidence(claim.key).usable[0].capture, capture)
                sim.set_mobility_mode('builtin')
                self.assertIsNone(sim.passive_evidence(claim.key))
                self.assertIsNone(sim.evidence_collection.query_state(query.query_id))
            finally:
                if sim.sumo_bridge:
                    sim.sumo_bridge.close()

    def test_live_m4_session_survives_native_reconnect_and_resets_on_provider_change(self):
        sim = make_live()
        with patch('backend.mobility.sumo.build_sumo', return_value=self.cfg):
            sim.set_mobility_mode('sumo')
            try:
                for _ in range(350):
                    sim.step(.1)
                    connected = [v for v in sim.vehicles.values() if v.mobility_active and v.rsu]
                    if len(connected) >= 3:
                        break
                self.assertGreaterEqual(len(connected), 3)
                claimant, first, second = connected[:3]
                sensor = make_sensor((ObstructionEvent('native-live', OBSTRUCTION, sim.t, sim.t+2),))
                capture_from(sim, sensor, first.id)
                capture_from(sim, sensor, second.id, publish=False)
                claim = deliver_claim(sim, source=claimant.id)
                self.assertIsNotNone(grant(sim, claim))
                sim.step(.1)
                before = sim.live_verification_snapshot()
                self.assertEqual((before.live_session_count, before.outstanding_queries), (1, 1))
                sim.sumo_bridge.close()
                sim.step(.1)
                self.assertFalse(sim.running)
                self.assertAlmostEqual(before.now, sim.t, places=9)
                self.assertEqual(sim.live_verification_snapshot().sessions, before.sessions)
                sim.set_mobility_mode('sumo')
                self.assertEqual(sim.live_verification_snapshot().sessions, before.sessions)
                sim.set_running(True)
                sim.step(.1)
                outcome, = sim.live_verification_snapshot().recent_outcomes
                self.assertEqual(outcome.disposition, 'CORROBORATED')
                self.assertEqual(outcome.session.claim_key, claim.key)
                sim.set_mobility_mode('builtin')
                self.assertEqual(sim.live_verification_snapshot().recent_outcomes, ())
                self.assertNotEqual(sim.live_verification_snapshot().run_id, claim.key.run_id)
            finally:
                if sim.sumo_bridge:
                    sim.sumo_bridge.close()

    def run_session(self, duration, seed):
        sim = SimEngine(seed=seed)
        with patch('backend.mobility.sumo.build_sumo', return_value=self.cfg), \
                patch('backend.core.engine.plan_vehicle', side_effect=AssertionError('built-in planner used')), \
                patch('backend.core.engine.resolve_junctions', side_effect=AssertionError('built-in reservations used')), \
                patch('backend.core.engine.resolve_merges', side_effect=AssertionError('built-in merge used')):
            sim.set_mobility_mode('sumo')
            conn = sim.sumo_bridge.connection
            first, last, active_max = None, None, 0
            checkpoints = {}
            try:
                for tick in range(1, duration * 10 + 1):
                    sim.step(.1)
                    self.assertLessEqual(abs(sim.t - conn.simulation.getTime()), .100001)
                    ids = set(conn.vehicle.getIDList())
                    active_max = max(active_max, len(ids))
                    for vid, vehicle in sim.vehicles.items():
                        self.assertEqual(vehicle.mobility_active, vid in ids)
                        if vid not in ids:
                            continue
                        raw_x, raw_y = conn.vehicle.getPosition(vid)
                        ox, oy = sim.sumo_bridge.net_offset
                        self.assertAlmostEqual(vehicle.x, raw_x - ox, places=5)
                        self.assertAlmostEqual(vehicle.y, 660 - (raw_y - oy), places=5)
                        self.assertAlmostEqual(vehicle.speed, conn.vehicle.getSpeed(vid) * 3.6, places=5)
                        self.assertAlmostEqual(vehicle.angle, (conn.vehicle.getAngle(vid) - 90) % 360, places=5)
                        self.assertTrue(all(math.isfinite(v) for v in
                                            (vehicle.x, vehicle.y, vehicle.speed, vehicle.angle)))
                        self.assertGreaterEqual(vehicle.speed, 0)
                    if 'V07' in ids:
                        index = conn.vehicle.getRouteIndex('V07')
                        if first is None:
                            first = index
                        last = index
                    if tick % 600 == 0:
                        checkpoints[tick // 10] = (round(sim.t, 3), sim.totals['handovers'],
                                                  sim.totals['sent'], last)
                self.assertEqual(round(sim.t), duration)
                self.assertEqual(active_max, 12)
                self.assertIsNotNone(first)
                self.assertGreater(last, first)
                self.assertGreater(sim.totals['handovers'], 0)
                self.assertTrue(all(v.reputation == 1 and v.m2_stage == 'NORMAL'
                                    for v in sim.vehicles.values()))
                self.assertFalse(sim.junction_claims)
                self.assertFalse(sim.merge_claims)
                return checkpoints
            finally:
                sim.sumo_bridge.close()

    def test_60_180_300_second_sessions_and_seed_replay(self):
        results = {duration: self.run_session(duration, 14)
                   for duration in (60, 180, 300)}
        self.assertEqual(results[60], self.run_session(60, 14))
        for duration, checkpoints in results.items():
            self.assertEqual(checkpoints[duration][0], duration)

    def test_late_departure_route_exhaustion_and_same_id_reappearance(self):
        with tempfile.TemporaryDirectory(prefix='marsnet-sumo-short-route-') as folder:
            cfg = build_sumo(Path(folder))
            route_file = Path(folder) / 'city.rou.xml'
            tree = ET.parse(route_file)
            root = tree.getroot()
            route = root.find("route[@id='route-V01']")
            route.set('edges', route.get('edges').split()[0])
            root.find("vehicle[@id='V01']").set('depart', '10')
            tree.write(route_file, encoding='utf-8', xml_declaration=True)
            sim = SimEngine(seed=14)
            with patch('backend.mobility.sumo.build_sumo', return_value=cfg):
                sim.set_mobility_mode('sumo')
                vehicle = sim.vehicles['V01']
                vehicle.reputation = .42
                conn = sim.sumo_bridge.connection
                seen, disappeared, reappeared = False, False, False
                try:
                    for tick in range(1, 1001):
                        sim.t += .1
                        sim._move(.1)  # Isolate identity and route lifecycle from packets.
                        if tick < 100:
                            self.assertFalse(vehicle.mobility_active)
                        elif tick < 600:
                            seen |= vehicle.mobility_active
                            disappeared |= seen and not vehicle.mobility_active
                        elif tick == 600:
                            self.assertTrue(disappeared)
                            conn.vehicle.add('V01', 'route-V01', typeID='car', depart='now')
                        else:
                            reappeared |= vehicle.mobility_active
                    self.assertTrue(seen)
                    self.assertTrue(disappeared)
                    self.assertTrue(reappeared)
                    self.assertIs(sim.vehicles['V01'], vehicle)
                    self.assertEqual(vehicle.reputation, .42)
                    self.assertAlmostEqual(sim.t, conn.simulation.getTime(), delta=.1)
                finally:
                    sim.sumo_bridge.close()

    def test_native_disconnect_reconnect_keeps_paused_defense_state(self):
        sim = SimEngine(seed=14)
        with patch('backend.mobility.sumo.build_sumo', return_value=self.cfg):
            sim.set_mobility_mode('sumo')
            try:
                for _ in range(300):
                    sim.step(.1)
                vehicle = sim.vehicles['V07']
                before = (sim.t, sim.tick_index, vehicle.x, vehicle.y,
                          sim.totals['sent'], sim.totals['handovers'])
                vehicle.reputation, vehicle.m2_stage = .37, 'METER'
                sim.sumo_bridge.close()  # Mimic a transport closed at runtime.
                sim.step(.1)
                self.assertFalse(sim.running)
                self.assertIsNone(sim.sumo_bridge)
                self.assertEqual((sim.t, sim.tick_index), before[:2])
                sim.set_mobility_mode('sumo')
                self.assertIs(sim.vehicles['V07'], vehicle)
                self.assertEqual((vehicle.reputation, vehicle.m2_stage), (.37, 'METER'))
                self.assertAlmostEqual(vehicle.x, before[2], places=5)
                self.assertAlmostEqual(vehicle.y, before[3], places=5)
                self.assertEqual(sim.totals['sent'], before[4])
                self.assertFalse(sim.running)
            finally:
                if sim.sumo_bridge:
                    sim.sumo_bridge.close()

    def test_native_handovers_do_not_reset_defense_state(self):
        sim = SimEngine(seed=14)
        with patch('backend.mobility.sumo.build_sumo', return_value=self.cfg):
            sim.set_mobility_mode('sumo')
            rules = [dict(rule) for rule in sim.rules]
            for vehicle in sim.vehicles.values():
                vehicle.reputation, vehicle.m2_stage, vehicle.meter_expires = .37, 'METER', 999
            coordinator = HandoverController(sim)
            reader = object()
            try:
                for _ in range(600):
                    previous = sim.totals['handovers']
                    owners = {v.id: coordinator.ownership(v.id) for v in sim.vehicles.values()}
                    sim.t += .1
                    sim._move(.1)
                    if sim.totals['handovers'] == previous:
                        continue
                    for vehicle in sim.vehicles.values():
                        old = owners[vehicle.id]
                        current = coordinator.ownership(vehicle.id)
                        if current != old and current.rsu:
                            self.assertFalse(coordinator.is_current(old))
                            ticket = coordinator.begin(current, reader)
                            self.assertIsNotNone(coordinator.deliver_local(ticket))
                            self.assertIsInstance(coordinator.poll(ticket), Completion)
                self.assertGreater(sim.totals['handovers'], 0)
                self.assertTrue(all((v.reputation, v.m2_stage, v.meter_expires)
                                    == (.37, 'METER', 999) for v in sim.vehicles.values()))
                self.assertEqual(sim.rules, rules)
            finally:
                sim.sumo_bridge.close()

    def test_process_termination_step_and_read_failures_reconnect_repeatedly(self):
        sim = SimEngine(seed=41)
        with patch('backend.mobility.sumo.build_sumo', return_value=self.cfg):
            sim.set_mobility_mode('sumo')
            for _ in range(200):
                sim.step(.1)
            vehicle = sim.vehicles['V07']
            vehicle.reputation, vehicle.m2_stage, vehicle.meter_expires = .37, 'METER', 999
            rules = [dict(rule) for rule in sim.rules]
            labels = set()
            try:
                for failure in ('step', 'read', 'process'):
                    bridge = sim.sumo_bridge
                    conn = bridge.connection
                    labels.add(bridge.label)
                    before = (sim.t, sim.tick_index, sim.totals.copy(),
                              {vid: (v.x, v.y, v.mobility_active, v.rsu)
                               for vid, v in sim.vehicles.items()})
                    if failure == 'step':
                        original = conn.simulationStep

                        def fail_after_step(target):
                            original(target)
                            raise OSError('injected loss after SUMO step')

                        with patch.object(conn, 'simulationStep', side_effect=fail_after_step):
                            sim.step(.1)
                    elif failure == 'read':
                        original = conn.vehicle.getSpeed

                        def fail_during_read(vid):
                            if vid == 'V07':
                                raise OSError('injected vehicle read loss')
                            return original(vid)

                        with patch.object(conn.vehicle, 'getSpeed', side_effect=fail_during_read):
                            sim.step(.1)
                    else:
                        process = conn._process  # Only the SUMO child started by this test.
                        self.assertIsNotNone(process)
                        process.terminate()
                        process.wait(timeout=5)
                        sim.step(.1)
                    self.assertFalse(sim.running, failure)
                    self.assertIsNone(sim.sumo_bridge, failure)
                    self.assertIsNone(bridge.connection, failure)
                    conn._process.wait(timeout=5)
                    self.assertIsNotNone(conn._process.poll(), failure)
                    self.assertEqual((sim.t, sim.tick_index, sim.totals), before[:3], failure)
                    self.assertEqual({vid: (v.x, v.y, v.mobility_active, v.rsu)
                                      for vid, v in sim.vehicles.items()}, before[3], failure)
                    self.assertEqual((vehicle.reputation, vehicle.m2_stage, vehicle.meter_expires),
                                     (.37, 'METER', 999))
                    sim.set_mobility_mode('sumo')
                    self.assertFalse(sim.running)
                    self.assertIs(sim.vehicles['V07'], vehicle)
                    self.assertEqual(sim.rules, rules)
                    self.assertEqual((vehicle.reputation, vehicle.m2_stage, vehicle.meter_expires),
                                     (.37, 'METER', 999))
                    self.assertEqual((sim.t, sim.tick_index), before[:2])
                    self.assertEqual(sim.totals, before[2])
                    labels.add(sim.sumo_bridge.label)
                    sim.running = True
                    sim.step(.1)
                    self.assertTrue(sim.running)
                self.assertEqual(len(labels), 4)
            finally:
                if sim.sumo_bridge:
                    sim.sumo_bridge.close()

    def test_alternate_edge_speed_network_configuration(self):
        with tempfile.TemporaryDirectory(prefix='marsnet-sumo-alt-network-') as folder:
            root = Path(folder)
            cfg = build_sumo(root)
            edge_file = root / 'city.edg.xml'
            tree = ET.parse(edge_file)
            for edge in tree.getroot().findall('edge'):
                edge.set('speed', '16')
            tree.write(edge_file, encoding='utf-8', xml_declaration=True)
            result = subprocess.run([
                find_program('netconvert'), '--node-files', str(root / 'city.nod.xml'),
                '--edge-files', str(edge_file), '--output-file', str(root / 'city.net.xml'),
                '--no-turnarounds', 'true'], capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr[-1000:])
            sim = SimEngine(seed=27)
            with patch('backend.mobility.sumo.build_sumo', return_value=cfg):
                sim.set_mobility_mode('sumo')
                maximum_speed, maximum_allowed, maximum_lane_limit, active = 0, 0, 0, set()
                try:
                    for _ in range(600):
                        sim.step(.1)
                        for vid in sim.sumo_bridge.connection.vehicle.getIDList():
                            active.add(vid)
                            maximum_speed = max(maximum_speed,
                                                sim.sumo_bridge.connection.vehicle.getSpeed(vid))
                            maximum_allowed = max(maximum_allowed,
                                                  sim.sumo_bridge.connection.vehicle.getAllowedSpeed(vid))
                            lane = sim.sumo_bridge.connection.vehicle.getLaneID(vid)
                            maximum_lane_limit = max(maximum_lane_limit,
                                sim.sumo_bridge.connection.lane.getMaxSpeed(lane))
                    self.assertEqual(len(active), 12)
                    self.assertLessEqual(maximum_lane_limit, 16.1)
                    self.assertLessEqual(maximum_speed, maximum_allowed + .1)
                    self.assertGreater(sim.totals['handovers'], 0)
                    self.assertEqual(round(sim.t), 60)
                finally:
                    sim.sumo_bridge.close()


if __name__ == '__main__':
    unittest.main()
