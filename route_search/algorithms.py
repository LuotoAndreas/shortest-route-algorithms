"""Tutkimuksen kolme reitinhakualgoritmia ja työmäärämittarit."""

from collections import deque
from dataclasses import dataclass, field
import heapq
import math


Node = tuple[int, int]
NEIGHBORS = ((-1, 0), (0, -1), (0, 1), (1, 0))  # ylös, vasen, oikea, alas


@dataclass
class Work:
    expansion_events: int = 0
    valid_queue_pop_events: int = 0
    stale_queue_pop_events: int = 0
    neighbor_evaluation_events: int = 0
    path_reconstruction_steps: int = 0
    path_neighbor_evaluation_events: int = 0
    expanded_cells: set[Node] = field(default_factory=set)

    def as_dict(self):
        return {
            "expansion_events": self.expansion_events,
            "unique_expanded_cells": len(self.expanded_cells),
            "valid_queue_pop_events": self.valid_queue_pop_events,
            "stale_queue_pop_events": self.stale_queue_pop_events,
            "neighbor_evaluation_events": self.neighbor_evaluation_events,
            "path_reconstruction_steps": self.path_reconstruction_steps,
            "path_neighbor_evaluation_events": self.path_neighbor_evaluation_events,
        }


@dataclass
class Result:
    algorithm: str
    path: list[Node]
    distance: int | None
    success: bool
    work: Work


class Grid:
    """Kiinteä tieverkko ja ajon aikana suljettavat tieruudut."""

    def __init__(self, rows, cols, roads, blocked=()):
        self.rows = rows
        self.cols = cols
        self.roads = frozenset(roads)
        self.blocked = set(blocked)
        self.adjacency = {
            node: tuple(
                neighbor
                for dr, dc in NEIGHBORS
                if (neighbor := (node[0] + dr, node[1] + dc)) in self.roads
            )
            for node in self.roads
        }

    def copy(self):
        other = object.__new__(Grid)
        other.rows = self.rows
        other.cols = self.cols
        other.roads = self.roads
        other.blocked = set(self.blocked)
        other.adjacency = self.adjacency
        return other

    def block(self, node):
        if node not in self.roads:
            raise ValueError(f"Tieruudukon ulkopuolista solmua ei voi sulkea: {node}")
        self.blocked.add(node)

    def open(self, node):
        return node in self.roads and node not in self.blocked

    def neighbors(self, node):
        return tuple(neighbor for neighbor in self.adjacency.get(node, ()) if neighbor not in self.blocked)


def manhattan(first, second):
    return abs(first[0] - second[0]) + abs(first[1] - second[1])


def reconstruct(previous, start, goal, work, measure):
    if start == goal:
        return [start]
    if goal not in previous:
        return []
    path = [goal]
    current = goal
    while current != start:
        current = previous[current]
        path.append(current)
        if measure:
            work.path_reconstruction_steps += 1
    path.reverse()
    return path


def canonical_path(grid, start, goal):
    """Ajastamaton vertailureitti kiinteällä naapureiden järjestyksellä."""
    if not grid.open(start) or not grid.open(goal):
        return []
    queue = deque([start])
    previous = {}
    seen = {start}
    while queue:
        current = queue.popleft()
        if current == goal:
            return reconstruct(previous, start, goal, Work(), False)
        for neighbor in grid.neighbors(current):
            if neighbor not in seen:
                seen.add(neighbor)
                previous[neighbor] = current
                queue.append(neighbor)
    return []


def _best_first_search(algorithm, grid, start, goal, use_heuristic, measure):
    work = Work()
    if not grid.open(start) or not grid.open(goal):
        return Result(algorithm, [], None, False, work)

    queue = []
    serial = 0
    heapq.heappush(queue, (manhattan(start, goal) if use_heuristic else 0, serial, start))
    distance = {start: 0}
    previous = {}
    closed = set()

    while queue:
        priority, _, current = heapq.heappop(queue)
        expected = distance.get(current, math.inf) + (manhattan(current, goal) if use_heuristic else 0)
        if current in closed or priority != expected:
            if measure:
                work.stale_queue_pop_events += 1
            continue
        if measure:
            work.valid_queue_pop_events += 1
            work.expansion_events += 1
            work.expanded_cells.add(current)
        closed.add(current)
        if current == goal:
            break
        for neighbor in grid.neighbors(current):
            if measure:
                work.neighbor_evaluation_events += 1
            tentative = distance[current] + 1
            if tentative < distance.get(neighbor, math.inf):
                distance[neighbor] = tentative
                previous[neighbor] = current
                serial += 1
                priority = tentative + (manhattan(neighbor, goal) if use_heuristic else 0)
                heapq.heappush(queue, (priority, serial, neighbor))

    path = reconstruct(previous, start, goal, work, measure)
    return Result(algorithm, path, len(path) - 1 if path else None, bool(path), work)


def dijkstra(grid, start, goal, measure=True):
    return _best_first_search("Dijkstra", grid, start, goal, False, measure)


def astar(grid, start, goal, measure=True):
    return _best_first_search("A*", grid, start, goal, True, measure)


class DStarLite:
    """D* Lite tarvitsee luokan, koska se säilyttää tilansa tiesulkujen välillä."""

    def __init__(self, grid, start, goal, measure=True):
        self.grid = grid
        self.start = start
        self.goal = goal
        self.last_start = start
        self.km = 0
        self.measure = measure
        self.g = {node: math.inf for node in grid.roads}
        self.rhs = {node: math.inf for node in grid.roads}
        self.rhs[goal] = 0
        self.heap = []
        self.entries = {}
        self.work = Work()
        self._insert(goal)

    def _key(self, node):
        value = min(self.g[node], self.rhs[node])
        return value + manhattan(self.start, node) + self.km, value

    def _insert(self, node):
        key = self._key(node)
        self.entries[node] = key
        heapq.heappush(self.heap, (key, node))

    def _discard_stale(self):
        while self.heap:
            key, node = self.heap[0]
            if self.entries.get(node) == key:
                return
            heapq.heappop(self.heap)
            if self.measure:
                self.work.stale_queue_pop_events += 1

    def _top_key(self):
        self._discard_stale()
        return self.heap[0][0] if self.heap else (math.inf, math.inf)

    def _cost(self, _from_node, to_node):
        return 1 if self.grid.open(to_node) else math.inf

    def _update(self, node):
        if node != self.goal:
            best = math.inf
            for successor in self.grid.adjacency[node]:
                if self.measure:
                    self.work.neighbor_evaluation_events += 1
                best = min(best, self._cost(node, successor) + self.g[successor])
            self.rhs[node] = best
        self.entries.pop(node, None)
        if self.g[node] != self.rhs[node]:
            self._insert(node)

    def compute(self):
        while self._top_key() < self._key(self.start) or self.rhs[self.start] != self.g[self.start]:
            self._discard_stale()
            if not self.heap:
                break
            old_key, current = heapq.heappop(self.heap)
            if self.entries.get(current) != old_key:
                if self.measure:
                    self.work.stale_queue_pop_events += 1
                continue
            del self.entries[current]
            if self.measure:
                self.work.valid_queue_pop_events += 1
            new_key = self._key(current)
            if old_key < new_key:
                self._insert(current)
                continue
            if self.measure:
                self.work.expansion_events += 1
                self.work.expanded_cells.add(current)
            if self.g[current] > self.rhs[current]:
                self.g[current] = self.rhs[current]
                for predecessor in self.grid.adjacency[current]:
                    self._update(predecessor)
            else:
                self.g[current] = math.inf
                for predecessor in (*self.grid.adjacency[current], current):
                    self._update(predecessor)

    def move(self, new_start):
        self.km += manhattan(self.last_start, new_start)
        self.last_start = new_start
        self.start = new_start

    def path(self):
        if self.rhs[self.start] == math.inf:
            return []
        path = [self.start]
        current = self.start
        seen = set()
        while current != self.goal:
            if current in seen:
                return []
            seen.add(current)
            best_node = None
            best_key = (math.inf, (math.inf, math.inf))
            for neighbor in self.grid.adjacency[current]:
                if self.measure:
                    self.work.path_neighbor_evaluation_events += 1
                key = (self._cost(current, neighbor) + self.g[neighbor], neighbor)
                if key < best_key:
                    best_key = key
                    best_node = neighbor
            if best_node is None or best_key[0] == math.inf:
                return []
            current = best_node
            path.append(current)
            if self.measure:
                self.work.path_reconstruction_steps += 1
        return path

    def result(self):
        path = self.path()
        return Result("D* Lite", path, len(path) - 1 if path else None, bool(path), self.work)

    def search(self):
        self.work = Work()
        self.compute()
        return self.result()

    def replan(self, cell):
        self.work = Work()
        # Muutos ilmoitetaan aina, vaikka sulku ei olisi D* Liten valitsemalla tasapolkureitillä.
        for predecessor in (*self.grid.adjacency[cell], cell):
            self._update(predecessor)
        self.compute()
        return self.result()


def valid_path(grid, path, start, goal):
    if not path or path[0] != start or path[-1] != goal:
        return False
    if any(not grid.open(node) for node in path):
        return False
    return all(manhattan(first, second) == 1 for first, second in zip(path, path[1:]))


