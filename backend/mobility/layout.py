"""Map dimensions and route geometry for built-in mobility."""
import math

from .lanes import LaneRoute, junction_groups, junction_intervals

WIDTH, HEIGHT = 1100, 660
ROUTES = [
    [(90, 170), (1010, 170), (1010, 520), (90, 520)],
    [(90, 330), (1010, 330), (1010, 170), (90, 170)],
    [(270, 90), (270, 590), (840, 590), (840, 90)],
]
RSUS = [
    {"id": "RSU-1", "x": 300.0, "y": 185.0, "label": "Northwest gateway"},
    {"id": "RSU-2", "x": 825.0, "y": 185.0, "label": "Northeast gateway"},
    {"id": "RSU-3", "x": 550.0, "y": 505.0, "label": "South gateway"},
]
LANE_ROUTES = [LaneRoute(route) for route in ROUTES]
JUNCTION_INTERVALS = junction_intervals(LANE_ROUTES)
JUNCTION_GROUPS = junction_groups(JUNCTION_INTERVALS, LANE_ROUTES)

def position_on_route(route: list[tuple], progress: float) -> tuple[float, float, int, float]:
    segments = [(route[i], route[(i + 1) % len(route)]) for i in range(len(route))]
    lengths = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segments]
    perimeter = sum(lengths)
    pos = progress % perimeter
    for i, ((ax, ay), (bx, by)) in enumerate(segments):
        length = lengths[i]
        if pos <= length:
            frac = pos / length if length else 0
            return ax + frac * (bx - ax), ay + frac * (by - ay), i, math.degrees(math.atan2(by - ay, bx - ax))
        pos -= length
    return *route[0], 0, 0.0


def route_length(route: list[tuple]) -> float:
    return sum(math.hypot(route[(i + 1) % len(route)][0] - route[i][0],
                          route[(i + 1) % len(route)][1] - route[i][1])
               for i in range(len(route)))
