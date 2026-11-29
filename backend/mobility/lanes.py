"""Deterministic lane geometry and lightweight longitudinal driving model.

Canvas coordinates use metres approximately, y increases downward. This is a
teaching traffic model, not a calibrated microsimulator. Policy code is absent.
"""
from bisect import bisect_right
from dataclasses import dataclass
import math


LANE_OFFSET = 10.0
TURN_RADIUS = 14.0
ACCELERATION = 1.6  # m/s²
DECELERATION = 3.0
TURN_SPEED = 8.0
MIN_SPACING = 34.0  # centre spacing; accommodates oversized dashboard cars
SIGNALS = [(x, y) for x in (270, 840) for y in (170, 330, 520)]
JUNCTION_RADIUS = 34.0  # includes the swept crossing lanes and rounded turns
JUNCTION_APPROACH = 170.0  # braking room from the fastest default cruise
JUNCTION_MARGIN = 14.0  # keep a waiting car clear of a crossing lane
SIGNAL_STOP = 48.0  # centre distance; outside the reservation stop line
BRAKE_BUFFER = 6.0  # aim to settle before the hard safety boundary
MERGE_CLEARANCE = 14.0
MERGE_STOP_MARGIN = 20.0  # clearance plus the five-metre route sample step


def signal_green(x_axis, now):
    phase = now % 32
    return phase < 14 if x_axis else 16 <= phase < 30


class LaneRoute:
    """Offset orthogonal loop with sampled quadratic turns and arc-length lookup."""
    def __init__(self, centreline):
        self.centreline = tuple(centreline)
        corners = []
        for i, p in enumerate(centreline):
            before, after = centreline[i - 1], centreline[(i + 1) % len(centreline)]
            incoming = self.unit(before, p)
            outgoing = self.unit(p, after)
            # Right side of each directed road in screen coordinates.
            corners.append((p[0] - LANE_OFFSET * (incoming[1] + outgoing[1]),
                            p[1] + LANE_OFFSET * (incoming[0] + outgoing[0]), incoming, outgoing))
        self.points = []
        for x, y, incoming, outgoing in corners:
            a = (x - incoming[0] * TURN_RADIUS, y - incoming[1] * TURN_RADIUS)
            b = (x + outgoing[0] * TURN_RADIUS, y + outgoing[1] * TURN_RADIUS)
            for j in range(21):
                t = j / 20
                px = (1-t)**2*a[0] + 2*(1-t)*t*x + t*t*b[0]
                py = (1-t)**2*a[1] + 2*(1-t)*t*y + t*t*b[1]
                dx, dy = (1-t)*(x-a[0])+t*(b[0]-x), (1-t)*(y-a[1])+t*(b[1]-y)
                self.points.append((px, py, math.degrees(math.atan2(dy, dx)), 0 < j < 20))
        self.distances = [0.0]
        for a, b in zip(self.points, self.points[1:] + self.points[:1]):
            self.distances.append(self.distances[-1] + math.hypot(b[0]-a[0], b[1]-a[1]))
        self.length = self.distances[-1]

    @staticmethod
    def unit(a, b):
        length = math.hypot(b[0]-a[0], b[1]-a[1])
        return ((b[0]-a[0])/length, (b[1]-a[1])/length)

    def pose(self, progress):
        p = progress % self.length
        i = min(len(self.points)-1, bisect_right(self.distances, p)-1)
        a, b = self.points[i], self.points[(i+1) % len(self.points)]
        t = (p-self.distances[i]) / (self.distances[i+1]-self.distances[i])
        delta = (b[2]-a[2]+180) % 360 - 180
        return (a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t, a[2]+delta*t)

    def distance_to_turn(self, progress):
        p = progress % self.length
        candidates = [(d-p) % self.length for d, point in zip(self.distances, self.points) if point[3]]
        return min(candidates)


@dataclass
class DrivingPlan:
    speed: float  # km/h
    distance: float
    status: str
    committed_junction: tuple | None = None


def plan_vehicle(vehicle, vehicles, route, now, dt, seed):
    """Plan all cars against the same old snapshot; no iteration-order dependence."""
    speed = vehicle.speed / 3.6
    cruise = vehicle.cruise_speed / 3.6
    desired = cruise * (1 + .035 * math.sin(now*.13 + int(vehicle.id[1:])*1.7 + seed))
    status = 'cruising'
    hard_limit = float('inf')
    committed = vehicle.committed_junction
    if route.distance_to_turn(vehicle.progress) < 36:
        desired = min(desired, TURN_SPEED)
        status = 'turning'
    angle = math.radians(vehicle.angle)
    ux, uy = math.cos(angle), math.sin(angle)
    if committed and ((committed[0]-vehicle.x)*ux+(committed[1]-vehicle.y)*uy < -32
                      or math.hypot(committed[0]-vehicle.x,committed[1]-vehicle.y)>150):
        committed = None
    for other in vehicles:
        if other.id == vehicle.id or not other.mobility_active:
            continue
        dx, dy = other.x-vehicle.x, other.y-vehicle.y
        ahead, lateral = dx*ux+dy*uy, abs(-dx*uy+dy*ux)
        heading = abs((other.angle-vehicle.angle+180) % 360-180)
        if hasattr(route,'length') and other.route == vehicle.route:
            ahead=(other.progress-vehicle.progress) % route.length
            lateral,heading=0,0
            if ahead < 1e-6 and other.id < vehicle.id:
                desired, hard_limit, status = 0, 0, 'following'
                continue  # Deterministic leader for an identical starting pose.
        if ahead > 0 and lateral < 5 and heading < 20:
            gap = max(0, ahead-MIN_SPACING)
            safe_speed=max(0,math.sqrt((other.speed/3.6)**2+2*DECELERATION*gap)-DECELERATION*dt)
            following_speed=max(0,other.speed/3.6+(gap-1.2*speed)*.6)
            if min(safe_speed,following_speed) < desired:
                desired=min(desired,safe_speed,following_speed)
                hard_limit = min(hard_limit, gap)
                status = 'following'
    # Fixed-time teaching signals at the six central junctions; all-red phases
    # permit clearing. Stop lines sit before the crossing road, not on it.
    if abs(ux) > .98 or abs(uy) > .98:
        horizontal = abs(ux) > .98
        if not signal_green(horizontal, now):
            for x, y in SIGNALS:
                dx, dy = x-vehicle.x, y-vehicle.y
                ahead, lateral = dx*ux+dy*uy, abs(-dx*uy+dy*ux)
                remaining = ahead-SIGNAL_STOP
                if -SIGNAL_STOP <= remaining < 85 and lateral <= 12:
                    remaining=max(0,remaining)
                    late_change = (vehicle.movement not in ('slowing for junction','waiting at junction')
                                   and remaining < speed*speed/(2*DECELERATION)+speed*dt+2 and speed>1)
                    if committed == (x,y) or late_change:
                        committed=(x,y)
                        status='clearing junction'
                        continue  # Too close to stop safely when the phase changes.
                    desired = min(desired, max(0, math.sqrt(2*DECELERATION*remaining+(DECELERATION*dt)**2)-DECELERATION*dt))
                    hard_limit = min(hard_limit, remaining)
                    status = 'waiting at junction' if speed < .5 else 'slowing for junction'
    new_speed = max(0, min(speed+ACCELERATION*dt, max(speed-DECELERATION*dt, desired)))
    distance = min(new_speed*dt, hard_limit)
    return DrivingPlan(min(new_speed, distance/dt)*3.6, distance, status, committed)


def junction_intervals(routes):
    """Sample route arclengths once to locate entries into each conflict zone."""
    result = {}
    centres = list(dict.fromkeys((*SIGNALS,
                                  *(point for route in routes for point in route.centreline))))
    # A straight segment can cross another route far from every mapped corner.
    # Add those physical crossings as unsignaled reservation zones.
    for i, first in enumerate(routes):
        for second in routes[i + 1:]:
            for a, b in zip(first.points, first.points[1:] + first.points[:1]):
                rx, ry = b[0] - a[0], b[1] - a[1]
                for c, d in zip(second.points, second.points[1:] + second.points[:1]):
                    sx, sy = d[0] - c[0], d[1] - c[1]
                    denominator = rx * sy - ry * sx
                    if abs(denominator) < .5 * math.hypot(rx, ry) * math.hypot(sx, sy):
                        continue  # Near-parallel paths are handled by merge yielding.
                    qx, qy = c[0] - a[0], c[1] - a[1]
                    along_first = (qx * sy - qy * sx) / denominator
                    along_second = (qx * ry - qy * rx) / denominator
                    if 0 <= along_first <= 1 and 0 <= along_second <= 1:
                        crossing = (a[0] + along_first * rx, a[1] + along_first * ry)
                        if all(math.hypot(crossing[0] - x, crossing[1] - y) > 25
                               for x, y in centres):
                            centres.append(crossing)
    for route_id, route in enumerate(routes):
        count = math.ceil(route.length)
        step = route.length / count
        for centre in centres:
            inside = [math.hypot(route.pose(i * step)[0] - centre[0],
                                 route.pose(i * step)[1] - centre[1]) < JUNCTION_RADIUS
                      for i in range(count)]
            entries = []
            if all(inside):
                entries.append((0.0, route.length))
            else:
                for i in range(count):
                    if not inside[i] or inside[i - 1]:
                        continue
                    end = i
                    while inside[(end + 1) % count]:
                        end += 1
                    entries.append((i * step, ((end + 1) % count) * step))
            result[route_id, centre] = entries
    return result


def junction_groups(intervals, routes):
    """Share a claim across cycles in nearby zone acquisition order."""
    centres = list(dict.fromkeys(centre for _, centre in intervals))
    edges = {centre: set() for centre in centres}
    limit = 2 * (JUNCTION_RADIUS + JUNCTION_MARGIN)
    for first in centres:
        for second in centres:
            if first == second or math.dist(first, second) > limit:
                continue
            for route_id, route in enumerate(routes):
                if any(0 < (b[0] - a[0]) % route.length <= limit
                       for a in intervals[route_id, first]
                       for b in intervals[route_id, second]):
                    edges[first].add(second)

    def reachable(start):
        seen, pending = {start}, [start]
        while pending:
            for neighbour in edges[pending.pop()] - seen:
                seen.add(neighbour)
                pending.append(neighbour)
        return seen

    reach = {centre: reachable(centre) for centre in centres}
    groups, assigned = [], set()
    for centre in centres:
        if centre not in assigned:
            members = tuple(other for other in centres
                            if other in reach[centre] and centre in reach[other])
            groups.append(members)
            assigned.update(members)
    return tuple(groups)


def _limit(plan, remaining, current_speed, dt, status):
    """Brake toward a stop line; the distance cap is the final safety bound."""
    remaining = max(0.0, remaining)
    safe_speed = max(0.0, math.sqrt(2 * DECELERATION * max(0.0, remaining - BRAKE_BUFFER) +
                                    (DECELERATION * dt) ** 2) - DECELERATION * dt)
    speed = min(plan.speed / 3.6,
                max(max(0.0, current_speed / 3.6 - DECELERATION * dt), safe_speed))
    distance = min(plan.distance, speed * dt, remaining)
    return DrivingPlan(min(speed, distance / dt) * 3.6, distance, status,
                       plan.committed_junction)


def resolve_junctions(vehicles, routes, plans, intervals, claims, waits, now, dt,
                      groups=None):
    """One crossing claim per junction; queued cars gain deterministic age priority.

    A claim persists through the conflict zone, including all-red clearing. Cars
    still on the approach only keep it while their phase permits crossing.
    """
    by_id = {v.id: v for v in vehicles if v.mobility_active}
    for group in groups if groups is not None else junction_groups(intervals, routes):
        centre = group[0]  # Stable key for both the shared claim and wait age.
        approaching = []
        for v in by_id.values():
            route = routes[v.route]
            matches = []
            for member in group:
                for entry, end in intervals[v.route, member]:
                    span = route.length if end - entry == route.length else (end - entry) % route.length
                    inside = (v.progress - entry) % route.length < span
                    distance = (entry - v.progress) % route.length
                    if inside or distance <= JUNCTION_APPROACH:
                        heading = math.radians(route.pose(entry - 2)[2])
                        permitted = (inside or member not in SIGNALS
                                     or signal_green(abs(math.cos(heading)) > .98, now)
                                     or plans[v.id].committed_junction == member)
                        matches.append((inside, distance, permitted))
            if matches:
                inside = any(match[0] for match in matches)
                first = min(matches, key=lambda match: 0 if match[0] else match[1])
                approaching.append((v, inside, 0 if inside else first[1],
                                    inside or first[2]))
        occupied = {v.id for v, inside, _, _ in approaching if inside}
        previous = claims.get(centre)
        owner = previous
        if occupied and owner not in occupied:
            owner = None
        if owner not in by_id or not any(v.id == owner and (inside or permitted)
                                          for v, inside, _, permitted in approaching):
            owner = None
        if owner is None and occupied:
            owner = min(occupied)
        if owner is None and not occupied and previous in by_id:
            # Finish a close same-lane platoon before handing the zone to a
            # crossing route. A follower past its braking point cannot yield
            # smoothly when the previous car exits the circle.
            followers = [(v, distance) for v, inside, distance, permitted in approaching
                         if v.route == by_id[previous].route and not inside and permitted
                         and distance <= JUNCTION_MARGIN +
                         (v.speed / 3.6) ** 2 / (2 * DECELERATION) + 5]
            if followers:
                owner = min(followers, key=lambda item: (item[1], item[0].id))[0].id
        if owner is None:
            eligible = [(v, distance) for v, inside, distance, permitted in approaching
                        if not inside and permitted and distance <= 60]
            if eligible:
                owner = min(eligible, key=lambda item: (
                    item[1] > JUNCTION_MARGIN +
                    (item[0].speed / 3.6) ** 2 / (2 * DECELERATION),
                    -(now - waits.get((centre, item[0].id), now)),
                    item[1] / max(item[0].speed / 3.6, 1.0), item[0].id))[0].id
        if owner is None:
            for member in group:
                claims.pop(member, None)
        else:
            for member in group:
                claims[member] = owner
        active = set()
        for v, inside, distance, _ in approaching:
            key = (centre, v.id)
            active.add(key)
            if owner is None or v.id == owner or (by_id.get(owner) and v.route == by_id[owner].route):
                waits.pop(key, None)
            elif not inside:
                waits.setdefault(key, now)
                plans[v.id] = _limit(plans[v.id], distance - JUNCTION_MARGIN,
                                     v.speed, dt, 'yielding at junction')
            else:
                # An invalid initial placement may put two crossing routes in
                # the zone already. Freeze the loser until the owner clears.
                waits.setdefault(key, now)
                plans[v.id] = DrivingPlan(0, 0, 'yielding at junction',
                                           plans[v.id].committed_junction)
        for key in list(waits):
            if key[0] == centre and key not in active:
                waits.pop(key)


def resolve_merges(vehicles, routes, plans, waits, claims, now, dt):
    """Yield before a converging same-direction path; following takes over there."""
    pending = []
    for i, a in enumerate(vehicles):
        if not a.mobility_active:
            continue
        for b in vehicles[i + 1:]:
            if not b.mobility_active or a.route == b.route:
                continue
            if math.hypot(a.x - b.x, a.y - b.y) > 100:
                continue
            angle = math.radians(a.angle)
            dx, dy = b.x - a.x, b.y - a.y
            lateral = abs(-dx * math.sin(angle) + dy * math.cos(angle))
            heading = abs((a.angle - b.angle + 180) % 360 - 180)
            if lateral < 6 and heading < 20:
                continue  # Existing cross-route longitudinal following applies.
            samples_a = [(s, routes[a.route].pose(a.progress + s)) for s in range(0, 46, 5)]
            samples_b = [(s, routes[b.route].pose(b.progress + s)) for s in range(0, 46, 5)]
            conflicts = [(max(sa, sb), sa + sb, sa, sb) for sa, pa in samples_a
                         for sb, pb in samples_b
                         if math.hypot(pa[0] - pb[0], pa[1] - pb[1]) < MERGE_CLEARANCE
                         and abs((pa[2] - pb[2] + 180) % 360 - 180) < 30]
            if not conflicts:
                continue
            _, _, sa, sb = min(conflicts)
            if min(sa, sb) > 35:
                continue
            pair = tuple(sorted((a.id, b.id)))
            key_a, key_b = ('merge', a.id), ('merge', b.id)
            # A vehicle already on the shared path owns it. Otherwise age wins,
            # then estimated arrival and stable identity break ties.
            if sa == 0 and sb > 0:
                winner = a
            elif sb == 0 and sa > 0:
                winner = b
            elif claims.get(pair) == a.id and sa <= 30:
                winner = a
            elif claims.get(pair) == b.id and sb <= 30:
                winner = b
            else:
                rank_a = (-(now - waits.get(key_a, now)), sa / max(a.speed / 3.6, 1), a.id)
                rank_b = (-(now - waits.get(key_b, now)), sb / max(b.speed / 3.6, 1), b.id)
                winner = a if rank_a <= rank_b else b
            pending.append((pair, a, b, sa, sb, winner.id))

    # Pairwise claims can form a cycle at a multiway merge. Orient only that
    # cycle by one global order, starting with the car nearest its conflict.
    edges = {v.id: set() for v in vehicles}
    for _, a, b, _, _, winner in pending:
        edges[b.id if winner == a.id else a.id].add(winner)

    def reachable(start):
        seen, stack = {start}, [start]
        while stack:
            for neighbour in edges[stack.pop()] - seen:
                seen.add(neighbour)
                stack.append(neighbour)
        return seen

    reach = {vid: reachable(vid) for vid in edges}
    ranks, cycle_groups = {}, {}
    assigned = set()
    for vid in edges:
        if vid in assigned:
            continue
        component = {other for other in edges if other in reach[vid] and vid in reach[other]}
        assigned.update(component)
        if len(component) > 1:
            distance = {member: float('inf') for member in component}
            for _, a, b, sa, sb, _ in pending:
                if a.id in component:
                    distance[a.id] = min(distance[a.id], sa)
                if b.id in component:
                    distance[b.id] = min(distance[b.id], sb)
            order = sorted(component, key=lambda member: (
                distance[member], waits.get(('merge', member), now), member))
            ranks.update({member: index for index, member in enumerate(order)})
            cycle_groups.update({member: min(component) for member in component})

    blocked, active_pairs = set(), set()
    for pair, a, b, sa, sb, winner in pending:
        if a.id in ranks and cycle_groups.get(a.id) == cycle_groups.get(b.id):
            winner = a.id if ranks[a.id] < ranks[b.id] else b.id
        loser, remaining = (b, sb) if winner == a.id else (a, sa)
        active_pairs.add(pair)
        claims[pair] = winner
        blocked.add(loser.id)
        plans[loser.id] = _limit(plans[loser.id], remaining - MERGE_STOP_MARGIN,
                                 loser.speed, dt, 'yielding at merge')
    for key in list(waits):
        if key[0] == 'merge' and key[1] not in blocked:
            waits.pop(key)
    for vid in blocked:
        waits.setdefault(('merge', vid), now)
    for pair in list(claims):
        if pair not in active_pairs:
            claims.pop(pair)
