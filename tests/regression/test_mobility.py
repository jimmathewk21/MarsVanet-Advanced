"""Lane mobility, handover boundaries and native-adapter contracts; no GUI."""
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from backend.core.engine import SimEngine, Vehicle, LANE_ROUTES, JUNCTION_INTERVALS, JUNCTION_GROUPS
from backend.mobility.lanes import (LaneRoute, junction_intervals, junction_groups, plan_vehicle, MIN_SPACING,
                      resolve_junctions, resolve_merges)
from backend.mobility.sumo import SumoBridge


class MobilityTests(unittest.TestCase):
    @staticmethod
    def _car(vid, route_id, progress, speed=36, routes=LANE_ROUTES):
        car = Vehicle(vid, route_id, progress, speed, cruise_speed=speed)
        car.x, car.y, car.angle = routes[route_id].pose(progress)
        return car

    def _drive(self, cars, now, steps, routes=LANE_ROUTES, intervals=JUNCTION_INTERVALS,
               seed=14, check=None):
        claims, merge_claims, waits = {}, {}, {}
        groups = junction_groups(intervals, routes) if intervals is not None else None
        closest = float('inf')
        yielded = set()
        for tick in range(steps):
            t = now + tick * .1
            plans = {v.id: plan_vehicle(v, cars, routes[v.route], t, .1, seed)
                     for v in cars}
            if intervals is not None:
                resolve_junctions(cars, routes, plans, intervals, claims, waits, t, .1,
                                  groups)
            resolve_merges(cars, routes, plans, waits, merge_claims, t, .1)
            if check is not None:
                check(claims, plans, t)
            for v in cars:
                plan = plans[v.id]
                v.progress += plan.distance
                v.speed, v.movement = plan.speed, plan.status
                v.committed_junction = plan.committed_junction
                v.x, v.y, v.angle = routes[v.route].pose(v.progress)
                if 'yielding' in v.movement:
                    yielded.add(v.id)
            for i, a in enumerate(cars):
                for b in cars[i + 1:]:
                    closest = min(closest, math.hypot(a.x - b.x, a.y - b.y))
        return closest, yielded, claims, waits

    def test_perpendicular_claim_and_queue_release(self):
        centre = (270, 170)
        a_entry = JUNCTION_INTERVALS[0, centre][0][0]
        b_entry = JUNCTION_INTERVALS[2, centre][0][0]
        lead = self._car('V01', 0, a_entry - 45)
        follower = self._car('V03', 0, a_entry - 85)
        cross = self._car('V02', 2, b_entry - 45)
        lead.committed_junction = centre  # clears a late horizontal phase change
        closest, yielded, _, _ = self._drive([lead, follower, cross], 16, 400)
        self.assertGreaterEqual(closest, 14)
        self.assertTrue(yielded)
        self.assertGreater(lead.progress, a_entry + 20)
        self.assertGreater(follower.progress, a_entry + 20)
        self.assertGreater(cross.progress, b_entry + 20)

    def test_conflicting_outer_turns(self):
        centre = (1010, 330)
        a_entry = JUNCTION_INTERVALS[0, centre][0][0]
        b_entry = JUNCTION_INTERVALS[1, centre][0][0]
        a = self._car('V01', 0, a_entry - 35)
        b = self._car('V02', 1, b_entry - 35)
        closest, yielded, _, _ = self._drive([a, b], 1, 300)
        self.assertGreaterEqual(closest, 14)
        self.assertTrue(yielded)
        self.assertGreater(a.progress, a_entry + 20)
        self.assertGreater(b.progress, b_entry + 20)

    def test_two_simultaneous_turns_share_one_corner(self):
        centre = (90, 170)
        a_entry = JUNCTION_INTERVALS[0, centre][0][0]
        b_entry = JUNCTION_INTERVALS[1, centre][0][0]
        a = self._car('V01', 0, a_entry - 30)
        b = self._car('V02', 1, b_entry - 30)
        closest, yielded, _, _ = self._drive([a, b], 1, 180)
        self.assertGreaterEqual(closest, 14)
        self.assertTrue(yielded)
        self.assertGreater(a.progress, a_entry + 20)
        self.assertGreater(b.progress, b_entry + 20)

    def test_custom_midsegment_crossing_is_reserved(self):
        routes = [LaneRoute([(0, 0), (200, 0), (200, 200), (0, 200)]),
                  LaneRoute([(100, -100), (100, 100), (300, 100), (300, -100)])]
        crossing = (90, 10)
        progress = [min(range(int(route.length)),
                        key=lambda p: math.hypot(route.pose(p)[0] - crossing[0],
                                                  route.pose(p)[1] - crossing[1]))
                    for route in routes]
        intervals = junction_intervals(routes)
        self.assertTrue(any(math.hypot(x - crossing[0], y - crossing[1]) < 1
                            for _, (x, y) in intervals))
        a = self._car('V01', 0, progress[0] - 35, routes=routes)
        b = self._car('V02', 1, progress[1] - 35, routes=routes)
        closest, yielded, _, _ = self._drive([a, b], 1, 250, routes, intervals)
        self.assertGreaterEqual(closest, 14)
        self.assertTrue(yielded)
        self.assertGreater(a.progress, progress[0] + 20)
        self.assertGreater(b.progress, progress[1] + 20)

    def test_identical_starting_pose_has_stable_same_lane_leader(self):
        a = self._car('V01', 0, 400)
        b = self._car('V02', 0, 400)
        _, yielded, _, _ = self._drive([a, b], 1, 80)
        self.assertGreater(a.progress, b.progress)
        self.assertGreaterEqual(a.progress - b.progress, MIN_SPACING)
        self.assertEqual(yielded, set())  # Ordinary following, not a zone claim.

    def test_initial_cross_route_zone_overlap_freezes_one_vehicle(self):
        centre = (270, 170)
        a = self._car('V01', 0, sum(JUNCTION_INTERVALS[0, centre][0]) / 2)
        b = self._car('V02', 2, sum(JUNCTION_INTERVALS[2, centre][0]) / 2)
        a.committed_junction = centre
        cars = [a, b]
        plans = {v.id: plan_vehicle(v, cars, LANE_ROUTES[v.route], 16, .1, 14)
                 for v in cars}
        claims, waits = {}, {}
        resolve_junctions(cars, LANE_ROUTES, plans, JUNCTION_INTERVALS,
                          claims, waits, 16, .1)
        self.assertEqual(claims[centre], a.id)
        self.assertGreater(plans[a.id].distance, 0)
        self.assertEqual(plans[b.id].distance, 0)

    def test_adjacent_two_zone_cycle_releases_four_routes_deterministically(self):
        class Route:
            length = 1000
            def __init__(self, kind): self.kind = kind
            def distance_to_turn(self, progress): return 1000
            def pose(self, progress):
                if self.kind == 0: return progress - 54, 10., 0.
                if self.kind == 1: return 94 - progress, -10., 180.
                return (0. if self.kind == 2 else 40.), progress - 54, 90.

        routes = [Route(i) for i in range(4)]
        a, b = (0., 0.), (40., 0.)
        intervals = {(i, centre): [] for i in range(4) for centre in (a, b)}
        intervals.update({(0, a): [(20., 88.)], (0, b): [(60., 128.)],
                          (1, a): [(60., 128.)], (1, b): [(20., 88.)],
                          (2, a): [(20., 88.)], (3, b): [(20., 88.)]})
        self.assertEqual(junction_groups(intervals, routes), ((a, b),))
        self.assertTrue(all(len(group) == 1 for group in JUNCTION_GROUPS))

        def replay(seed):
            cars = [self._car(f'V{i+1:02}', i, -20, routes=routes) for i in range(4)]
            owners = []
            def check(claims, plans, _now):
                if claims:
                    self.assertEqual(set(claims), {a, b})
                    self.assertEqual(len(set(claims.values())), 1)
                    owners.append(next(iter(claims.values())))
                for car in cars:
                    self.assertLessEqual(abs(plans[car.id].speed - car.speed) / .36, 3.01)
            closest, yielded, claims, waits = self._drive(
                cars, 1, 600, routes, intervals, seed=seed, check=check)
            self.assertGreaterEqual(closest, 14)
            self.assertTrue(all(car.progress > 128 for car in cars))
            self.assertFalse(claims)
            self.assertFalse(waits)
            self.assertGreaterEqual(len(yielded), 3)
            return owners, [(car.id, car.progress, car.speed) for car in cars]

        for seed in (1, 14, 34):
            with self.subTest(seed=seed):
                self.assertEqual(replay(seed), replay(seed))

    def test_three_zone_cycle_has_one_owner_and_bounded_release(self):
        a, b, c = (0., 0.), (40., 0.), (20., 34.6410161514)
        centres = (a, b, c)
        class Route:
            length = 1000
            def __init__(self, start, end):
                self.start = start
                self.ux = (end[0] - start[0]) / 40
                self.uy = (end[1] - start[1]) / 40
            def distance_to_turn(self, progress): return 1000
            def pose(self, progress):
                return (self.start[0] + (progress - 54) * self.ux,
                        self.start[1] + (progress - 54) * self.uy,
                        math.degrees(math.atan2(self.uy, self.ux)))
        routes = [Route(a, b), Route(b, c), Route(c, a)]
        intervals = {(i, centre): [] for i in range(3) for centre in centres}
        for i, (first, second) in enumerate(((a, b), (b, c), (c, a))):
            intervals[i, first], intervals[i, second] = [(20., 88.)], [(60., 128.)]
        self.assertEqual(junction_groups(intervals, routes), (centres,))
        cars = [self._car(f'V{i+1:02}', i, -20, routes=routes) for i in range(3)]
        def check(claims, plans, _now):
            if claims:
                self.assertEqual(set(claims), set(centres))
                self.assertEqual(len(set(claims.values())), 1)
            for car in cars:
                self.assertLessEqual(abs(plans[car.id].speed - car.speed) / .36, 3.01)
        closest, yielded, claims, waits = self._drive(
            cars, 1, 600, routes, intervals, check=check)
        self.assertGreaterEqual(closest, 14)
        self.assertEqual(yielded, {'V02', 'V03'})
        self.assertTrue(all(car.progress > 128 for car in cars))
        self.assertFalse(claims)
        self.assertFalse(waits)

    def test_converging_route_yields_then_releases(self):
        class MergeRoute:
            length = 1000
            def __init__(self, raised): self.raised = raised
            def distance_to_turn(self, progress): return 1000
            def pose(self, progress):
                if not self.raised:
                    return progress, 0., 0.
                if progress < 20:
                    return progress, 20 - progress, -45.
                return progress, 0., 0.
        routes = [MergeRoute(False), MergeRoute(True)]
        a = self._car('V01', 0, 0, routes=routes)
        b = self._car('V02', 1, 0, routes=routes)
        closest, yielded, _, waits = self._drive([a, b], 1, 120, routes, None)
        self.assertGreaterEqual(closest, 14)
        self.assertIn('V02', yielded)
        self.assertGreater(a.progress, 35)
        self.assertGreater(b.progress, 25)
        self.assertFalse(waits)

    def test_three_way_merge_releases_both_waiters(self):
        class MergeRoute:
            length = 1000
            def __init__(self, offset): self.offset = offset
            def distance_to_turn(self, progress): return 1000
            def pose(self, progress):
                if progress < 20:
                    return (progress, self.offset * (1 - progress / 20),
                            0 if self.offset == 0 else (-45 if self.offset > 0 else 45))
                return progress, 0., 0.
        routes = [MergeRoute(offset) for offset in (0, 20, -20)]
        cars = [self._car(f'V{i+1:02}', i, 0, routes=routes) for i in range(3)]
        closest, yielded, _, waits = self._drive(cars, 1, 200, routes, None)
        self.assertGreaterEqual(closest, 14)
        self.assertEqual(yielded, {'V02', 'V03'})
        self.assertTrue(all(car.progress > 40 for car in cars))
        self.assertFalse(waits)

    def test_four_way_merge_does_not_leave_a_claim_cycle(self):
        class MergeRoute:
            length = 1000
            def __init__(self, offset): self.offset = offset
            def distance_to_turn(self, progress): return 1000
            def pose(self, progress):
                if progress < 30:
                    return (progress, self.offset * (1 - progress / 30),
                            math.degrees(math.atan2(-self.offset / 30, 1)))
                return progress, 0., 0.
        routes = [MergeRoute(offset) for offset in (0, 20, -20, 40)]
        for start in (-20, -30):
            for seed in (1, 14, 34):
                with self.subTest(start=start, seed=seed):
                    cars = [self._car(f'V{i+1:02}', i, start, speed=30, routes=routes)
                            for i in range(4)]
                    def check(_claims, plans, _now):
                        if start == -30:  # This approach has full braking room.
                            for car in cars:
                                self.assertLessEqual(
                                    abs(plans[car.id].speed - car.speed) / .36, 3.01)
                    closest, yielded, _, waits = self._drive(
                        cars, 1, 500, routes, None, seed=seed, check=check)
                    self.assertGreaterEqual(closest, 14)
                    self.assertTrue(all(car.progress > 40 for car in cars))
                    self.assertFalse(waits)

    def test_four_adjacent_zone_cycle_and_queues_release(self):
        centres = ((0., 0.), (40., 0.), (40., 40.), (0., 40.))
        class Route:
            length = 1000
            def __init__(self, start, end):
                self.start = start
                self.ux = (end[0] - start[0]) / 40
                self.uy = (end[1] - start[1]) / 40
            def distance_to_turn(self, progress): return 1000
            def pose(self, progress):
                return (self.start[0] + (progress - 54) * self.ux,
                        self.start[1] + (progress - 54) * self.uy,
                        math.degrees(math.atan2(self.uy, self.ux)))
        routes = [Route(centres[i], centres[(i + 1) % 4]) for i in range(4)]
        intervals = {(i, centre): [] for i in range(4) for centre in centres}
        for i in range(4):
            intervals[i, centres[i]] = [(20., 88.)]
            intervals[i, centres[(i + 1) % 4]] = [(60., 128.)]
        self.assertEqual(junction_groups(intervals, routes), (centres,))
        for seed in (1, 14, 34):
            with self.subTest(seed=seed):
                cars = [self._car(f'V{i+1:02}', i, -20, speed=30, routes=routes)
                        for i in range(4)]
                def check(claims, plans, _now):
                    if claims:
                        self.assertEqual(set(claims), set(centres))
                        self.assertEqual(len(set(claims.values())), 1)
                    for car in cars:
                        self.assertLessEqual(abs(plans[car.id].speed-car.speed)/.36, 3.01)
                closest, yielded, claims, waits = self._drive(
                    cars, 1, 1000, routes, intervals, seed=seed, check=check)
                self.assertGreaterEqual(closest, 14)
                self.assertEqual(len(yielded), 3)
                self.assertTrue(all(car.progress > 128 for car in cars))
                self.assertFalse(claims)
                self.assertFalse(waits)

    def test_dense_signal_queue_and_simultaneous_crossings(self):
        centre = (840, 330)
        crossing = (270, 170)
        for seed in (1, 14, 34):
            with self.subTest(seed=seed):
                cars = [self._car(f'V{i+1:02}', route,
                                  JUNCTION_INTERVALS[route, centre][0][0] - 45 - 40 * rank)
                        for i, (route, rank) in enumerate(
                            [(r, k) for r in (1, 2) for k in range(4)])]
                start = {v.id: v.progress for v in cars}
                def check(_claims, plans, _now):
                    for car in cars:
                        self.assertLessEqual(abs(plans[car.id].speed-car.speed)/.36, 3.01)
                closest, yielded, _, waits = self._drive(
                    cars, 13.5, 1200, seed=seed, check=check)
                self.assertGreaterEqual(closest, 14)
                self.assertTrue(all(v.progress - start[v.id] > 200 for v in cars))
                self.assertFalse(waits)
                self.assertTrue(yielded)

                turns = [self._car(f'V{i+1:02}', i,
                                   JUNCTION_INTERVALS[i, crossing][0][0] - 50)
                         for i in range(3)]
                def turn_check(_claims, plans, _now):
                    for car in turns:
                        self.assertLessEqual(abs(plans[car.id].speed-car.speed)/.36, 3.01)
                closest, yielded, _, waits = self._drive(
                    turns, 13.5, 500, seed=seed, check=turn_check)
                self.assertGreaterEqual(closest, 14)
                self.assertEqual(len(yielded), 3)
                self.assertFalse(waits)

    def test_valid_custom_crossings_seed_grid(self):
        for shift in (0, 20, 40):
            routes = [LaneRoute([(0, 0), (240, 0), (240, 200), (0, 200)]),
                      LaneRoute([(100 + shift, -100), (100 + shift, 100),
                                 (300 + shift, 100), (300 + shift, -100)])]
            target = (90 + shift, 10)
            progress = [min(range(int(route.length)),
                            key=lambda p: math.hypot(route.pose(p)[0]-target[0],
                                                      route.pose(p)[1]-target[1]))
                        for route in routes]
            intervals = junction_intervals(routes)
            for seed in (1, 14, 34):
                with self.subTest(shift=shift, seed=seed):
                    cars = [self._car(f'V{i+1:02}', i, progress[i]-75,
                                      routes=routes) for i in range(2)]
                    def check(_claims, plans, _now):
                        for car in cars:
                            self.assertLessEqual(abs(plans[car.id].speed-car.speed)/.36, 3.01)
                    closest, _, _, _ = self._drive(
                        cars, 1, 300, routes, intervals, seed=seed, check=check)
                    self.assertGreaterEqual(closest, 14)
                    self.assertTrue(all(v.progress > progress[i] + 20
                                        for i, v in enumerate(cars)))

    def test_seed_replay_and_mobility_state_reset_after_queues(self):
        a, b = SimEngine(seed=29), SimEngine(seed=29)
        for _ in range(1000):
            a.step(.1); b.step(.1)
        self.assertEqual(a.status(), b.status())
        self.assertEqual(a.junction_claims, b.junction_claims)
        self.assertEqual(a.merge_claims, b.merge_claims)
        self.assertEqual(a.mobility_waits, b.mobility_waits)
        a.reset()
        self.assertEqual(a.junction_claims, {})
        self.assertEqual(a.merge_claims, {})
        self.assertEqual(a.mobility_waits, {})

    def test_queued_handover_preserves_vehicle_and_defense_state(self):
        sim = SimEngine(seed=14)
        vehicle = sim.vehicles['V07']
        vehicle.reputation, vehicle.m2_stage, vehicle.meter_expires = .37, 'METER', 999
        rules = [dict(rule) for rule in sim.rules]
        for _ in range(1800):
            sim.t += .1
            sim._move(.1)  # Exercise mobility/association without packet generation.
        self.assertIs(sim.vehicles['V07'], vehicle)
        self.assertGreater(vehicle.handovers, 0)
        self.assertEqual((vehicle.reputation, vehicle.m2_stage, vehicle.meter_expires),
                         (.37, 'METER', 999))
        self.assertEqual(sim.rules, rules)

    def test_combined_defense_and_queued_handover_replay(self):
        def replay():
            sim = SimEngine(seed=14)
            sim.set_scenario('combined')
            stages, queued_handovers = set(), 0
            previous = {v.id: v.handovers for v in sim.vehicles.values()}
            for _ in range(1200):
                sim.step(.1)
                stages.add(sim.vehicles[sim.attacker].m2_stage)
                queued_handovers += sum(
                    v.handovers > previous[v.id] and 'yielding' in v.movement
                    for v in sim.vehicles.values())
                previous = {v.id: v.handovers for v in sim.vehicles.values()}
            self.assertEqual(stages, {'NORMAL', 'METER', 'BLOCK'})
            self.assertGreater(sim.totals['invalid_safety'], 0)
            self.assertGreater(queued_handovers, 0)
            self.assertLess(sim.vehicles[sim.attacker].reputation, 1)
            self.assertTrue(all(v.reputation == 1 for v in sim.vehicles.values()
                                if v.id != sim.attacker))
            return sim.status(), queued_handovers
        self.assertEqual(replay(), replay())

    def test_default_layout_long_seed_spacing_and_release(self):
        for seed in (1, 14, 34, 77, 101):
            with self.subTest(seed=seed):
                sim = SimEngine(seed=seed)
                starts = {v.id: v.progress for v in sim.vehicles.values()}
                closest = float('inf')
                for _ in range(1800):
                    prior = {v.id: v.speed for v in sim.vehicles.values()}
                    sim.step(.1)
                    cars = list(sim.vehicles.values())
                    for i, a in enumerate(cars):
                        for b in cars[i + 1:]:
                            closest = min(closest, math.hypot(a.x - b.x, a.y - b.y))
                    for v in cars:
                        self.assertLessEqual(abs(v.speed - prior[v.id]) / .36, 3.01)
                self.assertGreaterEqual(closest, 14)
                self.assertTrue(all(v.progress - starts[v.id] > 100 for v in cars))

    def test_lane_geometry_stays_on_roads_and_wraps_continuously(self):
        for route in LANE_ROUTES:
            for i in range(int(route.length)):
                x,y,angle=route.pose(i)
                distance=min(*(abs(x-r) for r in (90,270,840,1010)),
                             *(abs(y-r) for r in (90,170,330,520,590)))
                self.assertLessEqual(distance,25)
                xx,yy,aa=route.pose(i+.5)
                self.assertLessEqual(math.hypot(xx-x,yy-y),.51)
                self.assertLess(abs((aa-angle+180)%360-180),8)
            first,last=route.pose(0),route.pose(route.length-1e-5)
            self.assertLess(math.hypot(first[0]-last[0],first[1]-last[1]),1e-4)

    def test_seed_replay_pause_and_reset(self):
        a,b=SimEngine(seed=34),SimEngine(seed=34)
        for _ in range(120): a.step(.1);b.step(.1)
        self.assertEqual(a.status(),b.status())
        a.set_running(False)
        positions=[(v.x,v.y,v.speed) for v in a.vehicles.values()]
        a.step(.2)
        self.assertEqual(positions,[(v.x,v.y,v.speed) for v in a.vehicles.values()])
        a.reset()
        self.assertEqual(a.mobility_model,'lane_v2')
        self.assertEqual(a.status()['vehicles'],SimEngine(seed=34).status()['vehicles'])

    def test_normal_driving_acceleration_and_safety_messages(self):
        sim=SimEngine()
        sim.config['loss_probability']=0
        for _ in range(600):
            speeds={v.id:v.speed for v in sim.vehicles.values()}
            sim.step(.1)
            for v in sim.vehicles.values():
                self.assertLessEqual(abs(v.speed-speeds[v.id])/.36,3.01)
                self.assertLessEqual(len(v.motion_trace),32)
        self.assertEqual(sim.totals['invalid_safety'],0)
        self.assertGreater(sim.totals['handovers'],0)

    def test_following_and_red_signal_stop(self):
        route=SimpleNamespace(distance_to_turn=lambda _:1000)
        car=SimpleNamespace(id='V01',x=150.,y=180.,angle=0.,speed=36.,cruise_speed=50.,
                            progress=0.,mobility_active=True,committed_junction=None,movement='cruising')
        lead=SimpleNamespace(id='V02',x=230.,y=180.,angle=0.,speed=0.,mobility_active=True)
        for i in range(100):
            plan=plan_vehicle(car,[car,lead],route,1,.1,14)
            car.x+=plan.distance;car.speed=plan.speed;car.movement=plan.status
            car.committed_junction=plan.committed_junction
            self.assertGreaterEqual(lead.x-car.x,MIN_SPACING-1e-6)
        car.x,car.speed,car.movement=190,20,'cruising'
        for i in range(100):
            plan=plan_vehicle(car,[car],route,16+i*.1,.1,14)
            car.x+=plan.distance;car.speed=plan.speed;car.movement=plan.status
            car.committed_junction=plan.committed_junction
            self.assertLessEqual(car.x,246.001)
        self.assertLess(car.speed,1)

    def test_coverage_hysteresis_and_rapid_handover_preserve_state(self):
        sim=SimEngine();v=sim.vehicles['V07']
        v.x,v.y,v.rsu=561,218,'RSU-1'
        for x in (561,564,561,563):
            v.x=x;sim._associate()
        self.assertEqual(v.handovers,0)
        v.reputation,v.m2_stage=.2,'METER'
        v.x=825;sim._associate();sim._associate()
        self.assertEqual(v.handovers,1)
        self.assertEqual((v.reputation,v.m2_stage),(.2,'METER'))
        v.x,v.y=-1000,-1000;sim._associate();sim.t+=5
        v.x,v.y=300,218;sim._associate();sim._associate()
        self.assertEqual(v.handovers,2)

    def test_rsu_path_counters_and_vehicle_receive_counts(self):
        sim=SimEngine();sim.config['loss_probability']=0
        v=sim.vehicles['V01'];rid=v.rsu
        self.assertTrue(sim._send(v.id,rid,'TELEMETRY',420))
        self.assertEqual(sim.rsu_stats[rid]['path_delivered'],1)
        self.assertTrue(sim._send(rid,v.id,'BEACON',100))
        self.assertEqual(v.received,1)
        rsu=next(r for r in sim.status()['rsus'] if r['id']==rid)
        self.assertIn(v.id,rsu['associated_vehicles'])
        self.assertEqual(rsu['traffic']['delivered_bytes'],520)

    def test_legacy_model_remains_constant_speed(self):
        sim=SimEngine(mobility_model='legacy');v=sim.vehicles['V01'];speed=v.speed
        sim.step(.1)
        self.assertEqual(v.speed,speed)
        self.assertEqual(sim.simulation_report()['metadata']['mobility_model'],'legacy')


class SumoAdapterTests(unittest.TestCase):
    def test_runtime_disconnect_pauses_without_partial_tick_and_reconnects(self):
        sim = SimEngine(seed=14)
        vehicle = sim.vehicles['V07']
        vehicle.reputation, vehicle.m2_stage = .37, 'METER'
        failed = SimpleNamespace(step=Mock(side_effect=ConnectionError('TraCI lost')),
                                 close=Mock())
        sim.mobility_mode, sim.sumo_bridge = 'sumo', failed
        before = (sim.t, sim.tick_index, sim.totals.copy())
        sim.step(.1)
        self.assertEqual((sim.t, sim.tick_index, sim.totals), before)
        self.assertFalse(sim.running)
        self.assertIsNone(sim.sumo_bridge)
        self.assertEqual(sim.mobility_mode, 'sumo')
        failed.close.assert_called_once()
        sim.step(.1)
        failed.step.assert_called_once()
        sim.running = True  # An external resume must not run lane_v2 under a SUMO badge.
        sim.step(.1)
        self.assertFalse(sim.running)
        self.assertEqual((sim.t, sim.tick_index), before[:2])

        refused = SimpleNamespace(start=Mock(side_effect=ConnectionError('still down')),
                                  close=Mock())
        with patch('backend.mobility.sumo.SumoBridge', return_value=refused):
            with self.assertRaisesRegex(ValueError, 'SUMO reconnect failed'):
                sim.set_mobility_mode('sumo')
        self.assertIsNone(sim.sumo_bridge)
        self.assertFalse(sim.running)
        refused.close.assert_called_once()

        provider = SimpleNamespace(start=Mock(), step=Mock(return_value={
            'V07': dict(x=200, y=180, angle=90, speed=20)}), close=Mock())
        with patch('backend.mobility.sumo.SumoBridge', return_value=provider):
            sim.set_mobility_mode('sumo')
        self.assertIs(sim.vehicles['V07'], vehicle)
        self.assertEqual((vehicle.reputation, vehicle.m2_stage), (.37, 'METER'))
        self.assertEqual((sim.t, sim.tick_index), before[:2])
        self.assertEqual(sim.totals['sent'], before[2]['sent'])
        self.assertIs(sim.sumo_bridge, provider)
        self.assertFalse(sim.running)
        self.assertEqual(vehicle.x, 200)

    def test_coordinate_heading_velocity_and_cumulative_clock(self):
        bridge=SumoBridge(seed=41)
        clock=[0.]
        calls=[]
        def step(target):
            calls.append(target);clock[0]=math.ceil((target-1e-9)*10)/10
        bridge.connection=SimpleNamespace(
            simulation=SimpleNamespace(getTime=lambda:clock[0]),simulationStep=step,
            vehicle=SimpleNamespace(getIDList=lambda:['V01','Visitor'],
              getPosition=lambda _:(210.,400.),getSpeed=lambda _:10.,getAngle=lambda _:0.))
        bridge.net_offset=(-90.,-70.)
        pos=bridge.step(.100001)['V01']
        self.assertEqual(pos,dict(x=300.,y=190.,speed=36.,angle=270.))
        bridge.step(.100001)
        self.assertAlmostEqual(calls[-1],.200002)
        self.assertEqual(set(bridge.positions()),{'V01'})
        self.assertNotEqual(bridge.label,SumoBridge().label)
        for bearing,expected in ((0,270),(90,0),(180,90),(270,180)):
            bridge.connection.vehicle.getAngle=lambda _,bearing=bearing:bearing
            self.assertEqual(bridge.positions()['V01']['angle'],expected)

    def test_launch_passes_seed_uses_own_connection_and_does_not_preadvance(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg=Path(folder)/'city.sumocfg';cfg.touch()
            (Path(folder)/'city.net.xml').write_text('<net><location netOffset="-90,-70"/></net>')
            connection=SimpleNamespace(simulation=SimpleNamespace(getTime=lambda:0),simulationStep=Mock(),close=Mock())
            traci=SimpleNamespace(start=Mock(),getConnection=Mock(return_value=connection))
            bridge=SumoBridge(seed=37)
            with patch.dict('sys.modules',{'traci':traci}),patch('backend.mobility.sumo.find_program',return_value='sumo'),patch('backend.mobility.sumo.build_sumo',return_value=cfg):
                bridge.start()
            command=traci.start.call_args.args[0]
            self.assertEqual(command[command.index('--seed')+1],'37')
            self.assertEqual(traci.start.call_args.kwargs['label'],bridge.label)
            connection.simulationStep.assert_not_called()
            bridge.close();bridge.close()
            connection.close.assert_called_once()
            connection.close.reset_mock()
            connection.simulation.getTime=Mock(side_effect=RuntimeError('connection lost'))
            with patch.dict('sys.modules',{'traci':traci}),patch('backend.mobility.sumo.find_program',return_value='sumo'),patch('backend.mobility.sumo.build_sumo',return_value=cfg):
                with self.assertRaisesRegex(ValueError,'Unable to launch SUMO'):SumoBridge().start()
            connection.close.assert_called_once()

    def test_missing_native_program_never_launches(self):
        traci=SimpleNamespace(start=Mock())
        with patch.dict('sys.modules',{'traci':traci}),patch('backend.mobility.sumo.find_program',return_value=None):
            with self.assertRaisesRegex(ValueError,'executable not found'):SumoBridge().start()
        traci.start.assert_not_called()

    def test_departure_arrival_and_reappearance_preserve_identity(self):
        sim=SimEngine();v=sim.vehicles['V01'];v.reputation=.3
        snapshots=iter([{}, {'V01':dict(x=200,y=180,angle=0,speed=0)}, {},
                        {'V01':dict(x=202,y=180,angle=0,speed=10)}])
        sim.mobility_mode='sumo';sim.sumo_bridge=SimpleNamespace(step=lambda _:next(snapshots))
        sim.step(.1)
        self.assertFalse(v.mobility_active)
        self.assertEqual(sim.totals['sent'],0)
        self.assertFalse(v.motion_trace)
        sim.step(.1)
        self.assertTrue(v.mobility_active);self.assertEqual(v.movement,'stopped')
        sim.step(.1);self.assertFalse(v.mobility_active)
        sim.step(.1);self.assertIs(v,sim.vehicles['V01'])
        self.assertEqual(v.reputation,.3)
        self.assertEqual(v.x,202)


if __name__=='__main__':unittest.main()
