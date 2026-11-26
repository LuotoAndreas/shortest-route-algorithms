"""Sovittaa tutkimusalgoritmien tulokset Pygame-käyttöliittymälle."""

import time

from .algorithms import DStarLite as ResearchDStarLite
from .algorithms import Grid as ResearchGrid
from .algorithms import astar as research_astar
from .algorithms import canonical_path
from .algorithms import dijkstra as research_dijkstra


def _grid(gui_grid):
    roads = gui_grid.get_road_cells()
    blocked = roads.intersection(gui_grid.obstacles)
    return ResearchGrid(gui_grid.rows, gui_grid.cols, roads, blocked)


def _result(result, elapsed):
    return {
        "algorithm": result.algorithm,
        "path": result.path,
        # Tutkimusalgoritmit tallettavat laajennetut ruudut joukkona, eivät
        # aikajärjestyksessä. Lajittelu tekee GUI-visualisoinnista vakaan.
        "visited_order": sorted(result.work.expanded_cells),
        "calculation_time": elapsed,
        "visited_count": result.work.expansion_events,
        "path_length": max(0, len(result.path) - 1),
        "success": result.success,
    }


def _search(search_function, gui_grid, start, goal):
    started = time.perf_counter()
    result = search_function(_grid(gui_grid), start, goal)
    return _result(result, time.perf_counter() - started)


def dijkstra(gui_grid, start, goal):
    return _search(research_dijkstra, gui_grid, start, goal)


def astar(gui_grid, start, goal):
    return _search(research_astar, gui_grid, start, goal)


def route_exists_after_closure(gui_grid, start, goal, blocked_cell):
    """Tarkistaa BFS:llä, jääkö maali saavutettavaksi ehdotetun sulun jälkeen."""
    grid = _grid(gui_grid)
    if blocked_cell not in grid.roads or blocked_cell in (start, goal):
        return False
    grid.block(blocked_cell)
    return bool(canonical_path(grid, start, goal))


class DStarLite:
    """GUI:n odottama tilallinen rajapinta tutkimuksen D* Lite -luokalle."""

    def __init__(self, gui_grid, start, goal):
        self.gui_grid = gui_grid
        self.grid = _grid(gui_grid)
        self.planner = ResearchDStarLite(self.grid, start, goal)
        self.pending_obstacle = None
        self.current = None
        self.visited_order = []

    def compute_shortest_path(self, reset_visited=True):
        if self.current is None:
            self.current = self.planner.search()
        elif self.pending_obstacle is not None:
            self.current = self.planner.replan(self.pending_obstacle)
            self.pending_obstacle = None
        else:
            self.planner.work = type(self.planner.work)()
            self.planner.compute()
            self.current = self.planner.result()
        self.visited_order = sorted(self.current.work.expanded_cells)

    def get_path(self):
        return list(self.current.path) if self.current is not None else []

    def move_start(self, new_start):
        self.planner.move(new_start)

    def update_obstacle(self, obstacle_position):
        if obstacle_position not in self.grid.blocked:
            self.grid.block(obstacle_position)
        self.pending_obstacle = obstacle_position

    def get_current_result(self, calculation_time):
        if self.current is None:
            self.compute_shortest_path()
        return _result(self.current, calculation_time)


def dstar_lite_search(gui_grid, start, goal):
    started = time.perf_counter()
    planner = DStarLite(gui_grid, start, goal)
    planner.compute_shortest_path()
    return planner.get_current_result(time.perf_counter() - started)
