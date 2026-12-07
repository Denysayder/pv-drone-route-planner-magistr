"""Search, sortie splitting and scheduling for the flat-ground planner."""

import heapq
import math
from dataclasses import dataclass
from datetime import datetime

from shapely.geometry import box
from shapely.ops import unary_union


class DomainError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(message)


def fail(code, message):
    raise DomainError(code, message)


@dataclass(frozen=True)
class PlanningMethods:
    coverage: str = 'scanline'
    navigation: str = 'visibility_dijkstra'
    split: str = 'greedy'
    schedule: str = 'uuid'
    grid_step_m: float = 10.0

    def __post_init__(self):
        options = {
            'coverage': ('scanline', 'bcd'),
            'navigation': ('visibility_dijkstra', 'visibility_astar', 'visibility_time_astar',
                           'grid_astar', 'grid_astar_shortcut'),
            'split': ('greedy', 'dp', 'bounded_dp'),
            'schedule': ('uuid', 'longest_first', 'exact', 'uuid_fallback'),
        }
        for name, choices in options.items():
            if getattr(self, name) not in choices:
                raise ValueError(f'Unsupported planning method for {name}: {getattr(self, name)}')


def polygons(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == 'Polygon':
        return [geometry]
    return [piece for child in getattr(geometry, 'geoms', ()) for piece in polygons(child)]


def boustrophedon_cells(area, check):
    """Sweep perpendicular to the strips. Continue a cell only at 1:1 events."""
    minx, _, maxx, _ = area.bounds
    levels = sorted({
        y for poly in polygons(area) for ring in (poly.exterior, *poly.interiors)
        for _, y in ring.coords
    })
    slabs_by_cell = []
    previous = []
    for low, high in zip(levels, levels[1:]):
        check()
        pieces = sorted(polygons(area.intersection(box(minx, low, maxx, high))),
                        key=lambda piece: piece.bounds)
        incoming = [[i for i, (old, _) in enumerate(previous)
                     if old.intersection(piece).length > 0] for piece in pieces]
        degrees = [0] * len(previous)
        for sources in incoming:
            for i in sources:
                degrees[i] += 1
        current = []
        for piece, sources in zip(pieces, incoming):
            if len(sources) == 1 and degrees[sources[0]] == 1:
                cell = previous[sources[0]][1]
            else:
                cell = len(slabs_by_cell)
                slabs_by_cell.append([])
            slabs_by_cell[cell].append(piece)
            current.append((piece, cell))
        previous = current
    return [unary_union(slabs) for slabs in slabs_by_cell]


def shortest_path(start, goal, neighbors, estimate, check):
    """A* with consistent heuristic. A zero estimate gives Dijkstra's algorithm."""
    costs, predecessors = {start: 0.0}, {}
    queue = [(estimate(start), 0.0, start)]
    expanded = 0
    while queue:
        check()
        _, cost, node = heapq.heappop(queue)
        if cost != costs[node]:
            continue
        expanded += 1
        if node == goal:
            path = [goal]
            while path[-1] != start:
                path.append(predecessors[path[-1]])
            return path[::-1], expanded
        for neighbor, weight in neighbors(node):
            candidate = cost + weight
            if candidate < costs.get(neighbor, math.inf) - 1e-9:
                costs[neighbor], predecessors[neighbor] = candidate, node
                heapq.heappush(queue, (candidate + estimate(neighbor), candidate, neighbor))
    return None, expanded


SPLIT_EXACT_LIMIT = 256


def sortie_breaks(approach, survey, transfer, returns, overhead, budget, swap, method, check):
    """Return exclusive end indices for consecutive sorties, or None if infeasible."""
    n = len(survey)
    if budget is None:
        return [n]
    if method == 'greedy' or (method == 'bounded_dp' and n > SPLIT_EXACT_LIMIT):
        ends = []
        start = 0
        spent = overhead + approach(0)
        for i, work in enumerate(survey):
            check()
            extra = transfer[i - 1] if i > start else 0.0
            if spent + extra + work + returns(i) > budget:
                if i == start:
                    return None
                ends.append(i)
                start, spent, extra = i, overhead + approach(i), 0.0
                if spent + work + returns(i) > budget:
                    return None
            spent += extra + work
        return [*ends, n]

    # A vertex is a prefix length, and an edge is one feasible sortie.
    costs = [(math.inf, math.inf)] * (n + 1)
    costs[0] = (0.0, 0)
    predecessor = [None] * (n + 1)
    for start in range(n):
        check()
        cost, count = costs[start]
        if not math.isfinite(cost):
            continue
        spent = overhead + approach(start)
        for i in range(start, n):
            spent += survey[i] + (transfer[i - 1] if i > start else 0.0)
            if spent > budget:
                break
            duration = spent + returns(i)
            candidate = (cost + duration + (swap if start else 0), count + 1)
            if duration <= budget and candidate < costs[i + 1]:
                costs[i + 1], predecessor[i + 1] = candidate, start
    if predecessor[n] is None:
        return None
    ends = []
    while n:
        ends.append(n)
        n = predecessor[n]
    return ends[::-1]


SCHEDULE_EXACT_LIMIT = 12


def schedule_areas(durations, windows, swap, method, check):
    """Schedule indivisible areas on one aircraft. Times are UTC timestamps."""
    periods = [(datetime.fromisoformat(w.starts_at).timestamp(),
                datetime.fromisoformat(w.ends_at).timestamp(), w) for w in windows]

    def earliest(index, ready):
        for left, right, window in periods:
            start = max(left, ready)
            if start + durations[index] <= right + 1e-6:
                return index, window, start
        return None

    if method != 'exact':
        order = list(range(len(durations)))
        if method == 'longest_first':
            order.sort(key=lambda i: (-durations[i], i))
        ready, schedule = -math.inf, []
        for i in order:
            check()
            placement = earliest(i, ready)
            if placement is None:
                if method == 'uuid_fallback' and len(order) <= SCHEDULE_EXACT_LIMIT:
                    alternative, _ = schedule_areas(durations, windows, swap, 'exact', check)
                    if alternative is not None:
                        return alternative, None
                return None, i
            schedule.append(placement)
            ready = placement[2] + durations[i] + swap
        return schedule, None

    if len(durations) > SCHEDULE_EXACT_LIMIT:
        fail('COMPLEXITY_LIMIT', 'Точний розклад підтримує не більш як 12 ділянок.')
    size = 1 << len(durations)
    ready = [math.inf] * size
    ready[0] = -math.inf
    predecessor = [None] * size
    for mask in range(size - 1):
        check()
        if ready[mask] == math.inf:
            continue
        for i, duration in enumerate(durations):
            bit = 1 << i
            if mask & bit:
                continue
            placement = earliest(i, ready[mask])
            if placement is None:
                continue
            finish = placement[2] + duration + swap
            state = mask | bit
            if finish < ready[state]:
                ready[state], predecessor[state] = finish, (mask, placement)
    schedule = []
    mask = size - 1
    if mask and predecessor[mask] is None:
        return None, None
    while mask:
        mask, placement = predecessor[mask]
        schedule.append(placement)
    return schedule[::-1], None
