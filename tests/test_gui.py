from contextlib import redirect_stdout
import io
import math
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from route_search.gui_adapter import DStarLite, astar, dijkstra, dstar_lite_search
from route_search.gui import (
    NO_SUITABLE_AUTO_OBSTACLE,
    add_automatic_obstacle_if_needed,
    create_ui_buttons,
    load_city_map_to_grid,
    place_route_point_from_click,
    update_layout_for_screen,
)
from route_search.gui_grid import Grid
from route_search.maps import get_city_map_count, get_maps


SEARCHES = (dijkstra, astar, dstar_lite_search)


def corridor_grid(length=8):
    grid = Grid()
    grid.rows = 1
    grid.cols = length
    grid.road_cells = {(0, col) for col in range(length)}
    grid.base_obstacles = set()
    grid.obstacles = set()
    grid.start = (0, 0)
    grid.goal = (0, length - 1)
    return grid


class GuiAdapterTests(unittest.TestCase):
    def setUp(self):
        self.grid = Grid()
        self.grid.load_city_map("grid_city")

    def assert_gui_path(self, result, start=None):
        start = self.grid.start if start is None else start
        self.assertTrue(result["success"])
        self.assertEqual(result["path"][0], start)
        self.assertEqual(result["path"][-1], self.grid.goal)
        self.assertEqual(result["path_length"], len(result["path"]) - 1)

    def test_gui_map_waits_for_user_selected_start_and_goal(self):
        grid = Grid()
        load_city_map_to_grid(grid, 0)

        self.assertIsNone(grid.start)
        self.assertIsNone(grid.goal)

        roads = sorted(grid.get_road_cells())
        start, goal = roads[0], roads[-1]
        self.assertEqual(place_route_point_from_click(grid, *start), "start")
        self.assertEqual(place_route_point_from_click(grid, *goal), "goal")
        self.assertEqual(grid.start, start)
        self.assertEqual(grid.goal, goal)

    def test_route_points_cannot_be_placed_on_black_obstacle(self):
        grid = Grid()
        load_city_map_to_grid(grid, 0)
        obstacle = next(iter(grid.obstacles))

        self.assertIsNone(place_route_point_from_click(grid, *obstacle))
        self.assertIsNone(grid.start)

    def test_button_labels_have_no_step_numbers(self):
        grid = Grid()
        update_layout_for_screen(1100, 700, grid)
        labels = [button.label for button in create_ui_buttons()]

        self.assertFalse(any(label[0].isdigit() for label in labels))

    def test_all_three_algorithms_find_a_route(self):
        self.assertEqual(get_city_map_count(), 10)
        for search in SEARCHES:
            with self.subTest(search=search.__name__):
                result = search(self.grid, self.grid.start, self.grid.goal)
                self.assert_gui_path(result)
                self.assertGreater(result["visited_count"], 0)

    def test_static_algorithms_reroute_after_a_closure(self):
        for search in (dijkstra, astar):
            with self.subTest(search=search.__name__):
                initial = search(self.grid, self.grid.start, self.grid.goal)
                blocked = initial["path"][len(initial["path"]) // 2]
                self.grid.add_obstacle(*blocked)
                updated = search(self.grid, self.grid.start, self.grid.goal)
                self.assert_gui_path(updated)
                self.assertNotIn(blocked, updated["path"])
                self.grid.reset_to_base_map()

    def test_automatic_dynamic_closure_triggers_rerouting(self):
        for search in SEARCHES:
            with self.subTest(search=search.__name__):
                initial = search(self.grid, self.grid.start, self.grid.goal)
                trigger_index = max(1, int((len(initial["path"]) - 1) * 0.35) + 1)
                vehicle = initial["path"][trigger_index]
                blocked = add_automatic_obstacle_if_needed(
                    self.grid,
                    initial["path"],
                    trigger_index,
                    vehicle,
                    auto_obstacle_count=1,
                    auto_obstacles_added=0,
                )
                self.assertIsNotNone(blocked)
                updated = search(self.grid, vehicle, self.grid.goal)
                self.assert_gui_path(updated, start=vehicle)
                self.assertNotIn(blocked, updated["path"])
                self.grid.reset_to_base_map()

    def test_automatic_closures_on_all_maps_algorithms_and_route_pairs(self):
        formed_by_map = {city_map["name"]: 0 for city_map in get_maps()}
        attempts = 0
        skipped = 0

        for city_map in get_maps():
            roads = sorted(city_map["roads"])
            pairs = (
                (city_map["start"], city_map["goal"]),
                (roads[len(roads) // 5], roads[-len(roads) // 5 - 1]),
                (roads[len(roads) // 3], roads[-len(roads) // 3 - 1]),
            )
            for start, goal in pairs:
                for search in SEARCHES:
                    with self.subTest(map=city_map["name"], start=start, goal=goal, search=search.__name__):
                        grid = Grid()
                        grid.load_city_map(city_map["name"])
                        grid.set_start(*start)
                        grid.set_goal(*goal)
                        initial = search(grid, start, goal)
                        self.assertTrue(initial["success"])
                        self.assertGreaterEqual(len(initial["path"]), 4)
                        trigger_index = math.ceil((len(initial["path"]) - 1) * 0.35)
                        vehicle = initial["path"][trigger_index]
                        obstacles_before = set(grid.obstacles)

                        with redirect_stdout(io.StringIO()):
                            blocked = add_automatic_obstacle_if_needed(
                                grid,
                                initial["path"],
                                trigger_index,
                                vehicle,
                                auto_obstacle_count=1,
                                auto_obstacles_added=0,
                            )
                        attempts += 1

                        if blocked is NO_SUITABLE_AUTO_OBSTACLE:
                            skipped += 1
                            self.assertEqual(grid.obstacles, obstacles_before)
                            continue

                        formed_by_map[city_map["name"]] += 1
                        self.assertIn(blocked, initial["path"][trigger_index + 1:-1])
                        self.assertNotIn(blocked, (vehicle, goal))
                        self.assertEqual(grid.obstacles, obstacles_before | {blocked})
                        updated = search(grid, vehicle, goal)
                        self.assertTrue(updated["success"])
                        self.assertNotIn(blocked, updated["path"])

        self.assertEqual(attempts, 90)
        self.assertEqual(attempts, sum(formed_by_map.values()) + skipped)
        self.assertTrue(all(count > 0 for count in formed_by_map.values()), formed_by_map)

    def test_automatic_closure_is_skipped_when_no_alternative_exists(self):
        for search in SEARCHES:
            with self.subTest(search=search.__name__):
                grid = corridor_grid()
                initial = search(grid, grid.start, grid.goal)
                vehicle_index = 3
                obstacles_before = set(grid.obstacles)
                with redirect_stdout(io.StringIO()):
                    blocked = add_automatic_obstacle_if_needed(
                        grid,
                        initial["path"],
                        vehicle_index,
                        initial["path"][vehicle_index],
                        auto_obstacle_count=1,
                        auto_obstacles_added=0,
                    )
                self.assertIs(blocked, NO_SUITABLE_AUTO_OBSTACLE)
                self.assertEqual(grid.obstacles, obstacles_before)

    def test_manual_closure_may_disconnect_destination(self):
        for search in SEARCHES:
            with self.subTest(search=search.__name__):
                grid = corridor_grid()
                initial = search(grid, grid.start, grid.goal)
                grid.add_obstacle(*initial["path"][3])
                updated = search(grid, grid.start, grid.goal)
                self.assertFalse(updated["success"])
                self.assertEqual(updated["path"], [])

    def test_dstar_lite_keeps_state_and_reroutes(self):
        planner = DStarLite(self.grid, self.grid.start, self.grid.goal)
        planner.compute_shortest_path()
        initial = planner.get_path()
        new_start = initial[1]
        blocked = initial[len(initial) // 2]
        planner.move_start(new_start)
        self.grid.add_obstacle(*blocked)
        planner.update_obstacle(blocked)
        planner.compute_shortest_path()
        updated = planner.get_path()
        self.assertTrue(updated)
        self.assertEqual(updated[0], new_start)
        self.assertEqual(updated[-1], self.grid.goal)
        self.assertNotIn(blocked, updated)


if __name__ == "__main__":
    unittest.main()
