"""Continuous polygon checks with interchangeable graph representations."""

import math
import time

from shapely import prepare
from shapely.geometry import LineString, Point

from .planning_methods import fail, polygons, shortest_path


class Navigator:
    def __init__(self, free, deadline, method='visibility_dijkstra', transit_time=None,
                 transit_speed=1.0, grid_step=10.0):
        self.free, self.deadline = free, deadline
        prepare(self.free)
        self.method = method
        self.is_grid = method.startswith('grid_')
        self.transit_time, self.transit_speed = transit_time, transit_speed
        self.grid_step = grid_step
        self.nodes = sorted({
            tuple(c) for p in polygons(free) for ring in (p.exterior, *p.interiors)
            for c in list(ring.coords)[:-1]
        })
        self.edges = None
        self.cache = {}
        self.expanded = 0
        self.geometry_checks = 0
        self.grid_edges = {}
        if self.is_grid:
            if not math.isfinite(grid_step) or grid_step <= 0:
                raise ValueError('Grid step must be finite and positive.')
            minx, miny, maxx, maxy = free.bounds
            self.grid_origin = (minx, miny)
            self.grid_size = (math.floor((maxx - minx) / grid_step) + 1,
                              math.floor((maxy - miny) / grid_step) + 1) if not free.is_empty else (0, 0)
            if math.prod(self.grid_size) > 250_000:
                fail('COMPLEXITY_LIMIT', 'Сітка навігації перевищує 250 000 вузлів; збільште крок.')
        elif len(self.nodes) > 600:
            fail('COMPLEXITY_LIMIT', 'Спростіть геометрію: допускається щонайбільше 600 навігаційних вершин.')

    def check(self):
        if time.monotonic() > self.deadline:
            fail('PLANNER_LIMIT', 'Досягнуто межі розрахунку; поділіть ділянку.')

    def safe(self, a, b):
        self.geometry_checks += 1
        return self.free.covers(Point(a) if a == b else LineString([a, b]))

    def path(self, a, b):
        self.check()
        a, b = tuple(a), tuple(b)
        if (a, b) in self.cache:
            return self.cache[a, b]
        if self.safe(a, b):
            return [a, b] if a != b else [a]
        if not self.free.covers(Point(a)) or not self.free.covers(Point(b)):
            fail('UNREACHABLE_TRANSIT', 'Точка зльоту або маршруту поза дозволеною ділянкою польотів. Намалюйте полігон перельоту між точкою зльоту та ділянкою знімання або перемістіть точку зльоту.')
        path = self.grid_path(a, b) if self.is_grid else self.visibility_path(a, b)
        if path is None:
            fail('UNREACHABLE_TRANSIT', 'Не вдалося з’єднати відрізки знімання або майданчик без виходу за дозволені межі.')
        self.cache[a, b] = path
        self.cache[b, a] = path[::-1]
        return path

    def visibility_path(self, a, b):
        if self.edges is None:
            self.edges = [[] for _ in self.nodes]
            for i, x in enumerate(self.nodes):
                self.check()
                for j in range(i):
                    y = self.nodes[j]
                    if self.safe(x, y):
                        distance = math.dist(x, y)
                        self.edges[i].append((j, distance))
                        self.edges[j].append((i, distance))

        n = len(self.nodes)
        points = [*self.nodes, a, b]
        by_endpoint = ([], [])
        query_edges = [[] for _ in self.nodes]
        for i, endpoint in enumerate((a, b)):
            self.check()
            for j, point in enumerate(self.nodes):
                if self.safe(endpoint, point):
                    distance = math.dist(endpoint, point)
                    by_endpoint[i].append((j, distance))
                    query_edges[j].append((n + i, distance))

        by_time = self.method == 'visibility_time_astar'

        def neighbors(i):
            edges = by_endpoint[i - n] if i >= n else (*self.edges[i], *query_edges[i])
            return ((j, self.transit_time(d) if by_time and d else d) for j, d in edges)

        def estimate(i):
            if self.method == 'visibility_dijkstra':
                return 0.0
            distance = math.dist(points[i], b)
            return distance / self.transit_speed if by_time else distance

        path, expanded = shortest_path(n, n + 1, neighbors, estimate, self.check)
        self.expanded += expanded
        return [points[i] for i in path] if path is not None else None

    def grid_path(self, a, b):
        # Special node indices sit outside the grid.
        start, goal = (-1, 0), (-2, 0)
        step = self.grid_step

        def valid(node):
            return all(0 <= i < size for i, size in zip(node, self.grid_size))

        def point(node):
            if node == start:
                return a
            if node == goal:
                return b
            return tuple(origin + step * i for origin, i in zip(self.grid_origin, node))

        def endpoint_links(endpoint):
            x, y = (math.floor((v - o) / step) for v, o in zip(endpoint, self.grid_origin))
            return {(i, j): math.dist(endpoint, point((i, j)))
                    for i in range(x - 1, x + 3) for j in range(y - 1, y + 3)
                    if valid((i, j)) and self.safe(endpoint, point((i, j)))}

        approach, arrival = endpoint_links(a), endpoint_links(b)

        def neighbors(node):
            if node == start:
                yield from approach.items()
                return
            if node in arrival:
                yield goal, arrival[node]
            x, y = node
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    neighbor = (x + dx, y + dy)
                    if neighbor == node or not valid(neighbor):
                        continue
                    edge = (node, neighbor) if node < neighbor else (neighbor, node)
                    if edge not in self.grid_edges:
                        self.grid_edges[edge] = self.safe(point(node), point(neighbor))
                    if self.grid_edges[edge]:
                        yield neighbor, math.hypot(dx, dy) * step

        path, expanded = shortest_path(start, goal, neighbors,
                                       lambda node: math.dist(point(node), b), self.check)
        self.expanded += expanded
        if path is None:
            return None
        coordinates = []
        for node in path:
            coordinate = point(node)
            if not coordinates or coordinate != coordinates[-1]:
                coordinates.append(coordinate)
        if self.method == 'grid_astar_shortcut':
            # Keep extending the chord until the next node loses visibility.
            reduced = [coordinates[0]]
            for previous, node in zip(coordinates[1:], coordinates[2:]):
                self.check()
                if not self.safe(reduced[-1], node):
                    reduced.append(previous)
            coordinates = [*reduced, coordinates[-1]]
        return coordinates
