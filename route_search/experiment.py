"""Reitinhakututkimuksen skenaariot, validointi, mittaus ja CSV-tulokset."""

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import random
import statistics
import subprocess
import sys
import time

from .algorithms import Grid, DStarLite, astar, canonical_path, dijkstra, valid_path
from .maps import get_maps


# Kiinteät tutkimusasetukset
VERSION = "1.0"
MASTER_SEED = 20261003
CANDIDATE_LIMIT = 1000
MINIMUM_DISTANCE = 30
SCENARIOS_PER_MAP = 30
WARMUPS = 5
REPETITIONS = 30
ALGORITHMS = ("Dijkstra", "A*", "D* Lite")
TREATMENTS = (1, 3, 5)
TRIGGER_FRACTIONS = (0.15, 0.30, 0.45, 0.60, 0.75)
STUDY_POPULATION = (
    "Initially reachable trips supporting five sequential route-disrupting "
    "but route-preserving cell closures."
)
MANIFEST_FILE = "experiment_scenarios.csv"
EVENTS_FILE = "experiment_scenario_events.csv"
RESULTS_FILE = "experiment_results.csv"
EVENT_RESULTS_FILE = "experiment_event_results.csv"
TIMING_SAMPLES_FILE = "experiment_timing_samples.csv"
METADATA_FILE = "experiment_metadata.json"
OUTPUT_FILES = (
    MANIFEST_FILE,
    EVENTS_FILE,
    RESULTS_FILE,
    EVENT_RESULTS_FILE,
    TIMING_SAMPLES_FILE,
    METADATA_FILE,
)


# Tutkimusskenaarion tietomallit
@dataclass(frozen=True)
class Event:
    index: int
    trigger: int
    movement: tuple
    vehicle: tuple
    blocked: tuple
    distance_before: int
    distance_after: int
    path_before: tuple
    path_after: tuple
    candidate_count: int
    candidate_rank: int


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    seed: int
    base_index: int
    map_name: str
    map_display_name: str
    map_category: str
    map_sha256: str
    rows: int
    cols: int
    roads: frozenset
    start: tuple
    goal: tuple
    initial_distance: int
    events: tuple[Event, ...]
    candidate_attempt: int


class Rejected(Exception):
    pass


def stable_seed(*parts):
    data = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(data).digest()[:8], "big")


def map_hash(city_map):
    digest = hashlib.sha256()
    digest.update(f"{city_map['name']}|{city_map['rows']}|{city_map['cols']}|".encode())
    for row, col in sorted(city_map["roads"]):
        digest.update(f"{row},{col};".encode())
    return digest.hexdigest()


def trigger_steps(initial_distance):
    raw = [max(1, math.floor(initial_distance * fraction)) for fraction in TRIGGER_FRACTIONS]
    triggers = []
    for value in raw:
        if triggers:
            value = max(value, triggers[-1] + 1)
        triggers.append(value)
    if triggers[-1] >= initial_distance:
        raise Rejected("trigger_at_or_after_initial_arrival")
    return tuple(triggers)


def create_trace(city_map, start, goal, seed):
    """Luo viisi reitin rikkovaa mutta saavutettavuuden säilyttävää tiesulkua."""
    grid = Grid(city_map["rows"], city_map["cols"], city_map["roads"])
    path = canonical_path(grid, start, goal)
    if not path:
        raise Rejected("initial_unreachable")
    initial_distance = len(path) - 1
    if initial_distance < MINIMUM_DISTANCE:
        raise Rejected("distance_below_minimum")

    current = start
    travelled = 0
    events = []
    for index, trigger in enumerate(trigger_steps(initial_distance), start=1):
        movement_length = trigger - travelled
        if path[0] != current or movement_length <= 0 or movement_length >= len(path):
            raise Rejected(f"event_{index}_trigger_after_arrival")
        movement = tuple(path[: movement_length + 1])
        current = movement[-1]
        remaining = path[movement_length:]
        candidates = list(remaining[2:-1])
        if not candidates:
            raise Rejected(f"event_{index}_no_future_candidate")
        random.Random(stable_seed(seed, "closure", index)).shuffle(candidates)

        chosen = None
        new_path = []
        chosen_rank = 0
        for rank, candidate in enumerate(candidates, start=1):
            trial = grid.copy()
            trial.block(candidate)
            alternative = canonical_path(trial, current, goal)
            if alternative:
                chosen = candidate
                new_path = alternative
                chosen_rank = rank
                break
        if chosen is None:
            raise Rejected(f"event_{index}_no_route_preserving_candidate")

        grid.block(chosen)
        events.append(
            Event(
                index,
                trigger,
                movement,
                current,
                chosen,
                len(remaining) - 1,
                len(new_path) - 1,
                tuple(remaining),
                tuple(new_path),
                len(candidates),
                chosen_rank,
            )
        )
        path = new_path
        travelled = trigger
    return initial_distance, tuple(events)


def pair_from_index(roads, pair_index):
    first_index, remainder = divmod(pair_index, len(roads) - 1)
    second_index = remainder if remainder < first_index else remainder + 1
    return roads[first_index], roads[second_index]


def scenarios_for_map(city_map, map_index):
    roads = sorted(city_map["roads"])
    pair_count = len(roads) * (len(roads) - 1)
    tested = min(CANDIDATE_LIMIT, pair_count)
    indexes = random.Random(stable_seed(MASTER_SEED, city_map["name"], "base-pairs")).sample(
        range(pair_count), tested
    )
    accepted = []
    eligible = 0
    attempts_to_target = None
    rejections = Counter()

    for attempt, pair_index in enumerate(indexes, start=1):
        start, goal = pair_from_index(roads, pair_index)
        seed = stable_seed(MASTER_SEED, city_map["name"], start, goal)
        try:
            distance, events = create_trace(city_map, start, goal, seed)
        except Rejected as error:
            rejections[str(error)] += 1
            continue
        eligible += 1
        if len(accepted) < SCENARIOS_PER_MAP:
            base_index = len(accepted) + 1
            accepted.append(
                Scenario(
                    f"{city_map['name']}__{base_index:03d}",
                    seed,
                    base_index,
                    city_map["name"],
                    city_map["display_name"],
                    city_map["category"],
                    map_hash(city_map),
                    city_map["rows"],
                    city_map["cols"],
                    frozenset(city_map["roads"]),
                    start,
                    goal,
                    distance,
                    events,
                    attempt,
                )
            )
            if len(accepted) == SCENARIOS_PER_MAP:
                attempts_to_target = attempt

    report = {
        "map_index": map_index,
        "map_name": city_map["name"],
        "map_display_name": city_map["display_name"],
        "road_cell_count": len(roads),
        "possible_ordered_pair_count": pair_count,
        "candidate_limit": CANDIDATE_LIMIT,
        "candidate_attempts_tested": tested,
        "eligible_scenario_count": eligible,
        "selected_scenario_count": len(accepted),
        "attempts_required_for_30": attempts_to_target,
        "acceptance_rate": eligible / tested if tested else 0.0,
        "comfortable": (
            len(accepted) == SCENARIOS_PER_MAP
            and eligible >= SCENARIOS_PER_MAP * 2
            and attempts_to_target is not None
            and attempts_to_target <= CANDIDATE_LIMIT // 2
        ),
        "rejection_reasons": dict(sorted(rejections.items())),
    }
    return accepted, report


def generate_scenarios():
    scenarios = []
    reports = []
    for map_index, city_map in enumerate(get_maps()):
        selected, report = scenarios_for_map(city_map, map_index)
        scenarios.extend(selected)
        reports.append(report)
    return scenarios, reports


# Reittien oikeellisuuden validointi
def search(algorithm, grid, start, goal, measure):
    if algorithm == "Dijkstra":
        return dijkstra(grid, start, goal, measure)
    if algorithm == "A*":
        return astar(grid, start, goal, measure)
    raise ValueError(algorithm)


def validate_scenarios(scenarios):
    """Vertaa kaikkia kolmea algoritmia BFS-oraakkeliin jokaisessa verkkotilassa."""
    states = 0
    paths = 0
    for scenario in scenarios:
        grids = {name: Grid(scenario.rows, scenario.cols, scenario.roads) for name in ALGORITHMS}
        oracle_grid = Grid(scenario.rows, scenario.cols, scenario.roads)
        current = scenario.start
        planner = DStarLite(grids["D* Lite"], current, scenario.goal)
        results = (
            dijkstra(grids["Dijkstra"], current, scenario.goal),
            astar(grids["A*"], current, scenario.goal),
            planner.search(),
        )
        oracle = canonical_path(oracle_grid, current, scenario.goal)
        for result in results:
            if result.distance != len(oracle) - 1 or not valid_path(
                grids[result.algorithm], result.path, current, scenario.goal
            ):
                raise AssertionError(f"Virheellinen alkureitti: {scenario.scenario_id}, {result.algorithm}")
            paths += 1
        states += 1

        for event in scenario.events:
            for position in event.movement[1:]:
                planner.move(position)
            current = event.vehicle
            for grid in grids.values():
                grid.block(event.blocked)
            oracle_grid.block(event.blocked)
            oracle = canonical_path(oracle_grid, current, scenario.goal)
            results = (
                dijkstra(grids["Dijkstra"], current, scenario.goal),
                astar(grids["A*"], current, scenario.goal),
                planner.replan(event.blocked),
            )
            for result in results:
                if result.distance != len(oracle) - 1 or not valid_path(
                    grids[result.algorithm], result.path, current, scenario.goal
                ):
                    raise AssertionError(
                        f"Virheellinen uudelleenreititys: {scenario.scenario_id}, "
                        f"tapahtuma {event.index}, {result.algorithm}"
                    )
                paths += 1
            states += 1
    return {"scenarios_validated": len(scenarios), "graph_states_validated": states, "paths_validated": paths}


# Ajastamaton työmäärien keruu
def replay_work(scenario, closure_count, algorithm):
    grid = Grid(scenario.rows, scenario.cols, scenario.roads)
    current = scenario.start
    if algorithm == "D* Lite":
        planner = DStarLite(grid, current, scenario.goal, measure=True)
        initial = planner.search()
    else:
        planner = None
        initial = search(algorithm, grid, current, scenario.goal, True)
    events = []
    for event in scenario.events[:closure_count]:
        if planner:
            for position in event.movement[1:]:
                planner.move(position)
        current = event.vehicle
        grid.block(event.blocked)
        result = planner.replan(event.blocked) if planner else search(
            algorithm, grid, current, scenario.goal, True
        )
        events.append(result.work.as_dict())
    return {"initial": initial.work.as_dict(), "events": events}


# Ajastettu ajo: ympäristön muutos jää mittauksen ulkopuolelle
def timed_replay(scenario, closure_count, algorithm):
    grid = Grid(scenario.rows, scenario.cols, scenario.roads)
    current = scenario.start
    rows = []
    if algorithm == "D* Lite":
        started = time.perf_counter_ns()
        planner = DStarLite(grid, current, scenario.goal, measure=False)
        planner.search()
        elapsed = time.perf_counter_ns() - started
    else:
        planner = None
        started = time.perf_counter_ns()
        search(algorithm, grid, current, scenario.goal, False)
        elapsed = time.perf_counter_ns() - started
    rows.append({"phase": "initial", "event_index": 0, "elapsed_ns": elapsed})

    for event in scenario.events[:closure_count]:
        movement_ns = 0
        if planner:
            started = time.perf_counter_ns()
            for position in event.movement[1:]:
                planner.move(position)
            movement_ns = time.perf_counter_ns() - started
        current = event.vehicle
        grid.block(event.blocked)
        started = time.perf_counter_ns()
        if planner:
            planner.replan(event.blocked)
        else:
            search(algorithm, grid, current, scenario.goal, False)
        elapsed = time.perf_counter_ns() - started
        rows.append(
            {
                "phase": "replan",
                "event_index": event.index,
                "elapsed_ns": elapsed,
                "movement_maintenance_ns": movement_ns,
            }
        )
    return rows


def balanced_orders(seed):
    permutations = [
        (first, second, third)
        for first in ALGORITHMS
        for second in ALGORITHMS
        for third in ALGORITHMS
        if len({first, second, third}) == 3
    ]
    rng = random.Random(seed)
    orders = [tuple(rng.sample(ALGORITHMS, len(ALGORITHMS))) for _ in range(WARMUPS)]
    measured = []
    while len(measured) < REPETITIONS:
        cycle = list(permutations)
        rng.shuffle(cycle)
        measured.extend(cycle)
    return orders + measured[:REPETITIONS]


def percentile(values, probability):
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(ordered[lower])
    return ordered[lower] + (position - lower) * (ordered[upper] - ordered[lower])


def timing_statistics(values, prefix):
    median = statistics.median(values)
    q1 = percentile(values, 0.25)
    q3 = percentile(values, 0.75)
    return {
        f"{prefix}_ns_median": median,
        f"{prefix}_ns_q1": q1,
        f"{prefix}_ns_q3": q3,
        f"{prefix}_ns_iqr": q3 - q1,
        f"{prefix}_ns_mad": statistics.median(abs(value - median) for value in values),
        f"{prefix}_ns_p05": percentile(values, 0.05),
        f"{prefix}_ns_p95": percentile(values, 0.95),
        f"{prefix}_ns_min": min(values),
        f"{prefix}_ns_max": max(values),
    }


def execute_treatment(scenario, closure_count):
    seed = stable_seed(MASTER_SEED, scenario.scenario_id, closure_count, "algorithm-order")
    orders = balanced_orders(seed)
    samples = {algorithm: [] for algorithm in ALGORITHMS}
    raw_rows = []
    for replay_index, order in enumerate(orders):
        measured = replay_index >= WARMUPS
        repetition = replay_index - WARMUPS if measured else None
        for position, algorithm in enumerate(order, start=1):
            phases = timed_replay(scenario, closure_count, algorithm)
            if not measured:
                continue
            initial_ns = phases[0]["elapsed_ns"]
            replan_ns = sum(row["elapsed_ns"] for row in phases[1:])
            movement_ns = sum(row.get("movement_maintenance_ns", 0) for row in phases[1:])
            samples[algorithm].append(
                {
                    "initial": initial_ns,
                    "replanning": replan_ns,
                    "movement_maintenance": movement_ns,
                    "total_online": initial_ns + replan_ns + movement_ns,
                }
            )
            for phase in phases:
                raw_rows.append(
                    {
                        "scenario_id": scenario.scenario_id,
                        "closure_count": closure_count,
                        "algorithm": algorithm,
                        "repetition_index": repetition,
                        "execution_order_position": position,
                        "phase": phase["phase"],
                        "event_index": phase["event_index"],
                        "elapsed_ns": phase["elapsed_ns"],
                        "movement_maintenance_ns": phase.get("movement_maintenance_ns", 0),
                    }
                )
    return samples, raw_rows


def scenario_distance(scenario, closure_count):
    event = scenario.events[closure_count - 1]
    return event.trigger + event.distance_after


def build_result_row(scenario, closure_count, algorithm, timed_samples, work, run_id):
    """Yhdistää yhden käsittelyn ajoajat ja työmäärät päätulosriviksi."""
    travelled = scenario_distance(scenario, closure_count)
    initial_work = work["initial"]
    replanning_work = work["events"]
    row = {
        "experiment_version": VERSION,
        "run_identifier": run_id,
        "scenario_id": scenario.scenario_id,
        "base_scenario_index": scenario.base_index,
        "map_name": scenario.map_name,
        "treatment_id": f"closures_{closure_count}",
        "closure_count": closure_count,
        "algorithm": algorithm,
        "start_row": scenario.start[0],
        "start_col": scenario.start[1],
        "goal_row": scenario.goal[0],
        "goal_col": scenario.goal[1],
        "initial_shortest_distance_steps": scenario.initial_distance,
        "travelled_distance_steps": travelled,
        "excess_distance_steps": travelled - scenario.initial_distance,
        "arrived": True,
        "success": True,
        "all_paths_valid": True,
        "all_paths_optimal": True,
        "updates_received": closure_count,
        "replanning_queries": closure_count,
        "warmup_repetitions": WARMUPS,
        "measured_repetitions": REPETITIONS,
        **{f"initial_{key}": value for key, value in initial_work.items()},
        **{
            f"replanning_{field}_total": sum(item[field] for item in replanning_work)
            for field in initial_work
        },
    }
    for prefix in ("initial", "replanning", "movement_maintenance", "total_online"):
        row.update(timing_statistics([sample[prefix] for sample in timed_samples], prefix))
    return row


# Tulostiedostojen muodostaminen
def write_csv(path, rows):
    if not rows:
        raise ValueError(f"Tyhjää CSV-tiedostoa ei kirjoiteta: {path}")
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def manifest_rows(scenarios):
    rows = []
    for scenario in scenarios:
        row = {
            "experiment_version": VERSION,
            "master_seed": MASTER_SEED,
            "scenario_id": scenario.scenario_id,
            "scenario_seed": scenario.seed,
            "base_scenario_index": scenario.base_index,
            "map_name": scenario.map_name,
            "map_display_name": scenario.map_display_name,
            "map_category": scenario.map_category,
            "map_sha256": scenario.map_sha256,
            "grid_rows": scenario.rows,
            "grid_cols": scenario.cols,
            "start_row": scenario.start[0],
            "start_col": scenario.start[1],
            "goal_row": scenario.goal[0],
            "goal_col": scenario.goal[1],
            "minimum_initial_distance": MINIMUM_DISTANCE,
            "initial_shortest_distance_steps": scenario.initial_distance,
            "candidate_attempt_number": scenario.candidate_attempt,
            "closure_policy": "canonical_route_cell_seeded_route_preserving",
            "reachability_policy": "route_preserving",
            "canonical_neighbor_order": "up,left,right,down",
            "study_population": STUDY_POPULATION,
        }
        for event in scenario.events:
            row[f"trigger_step_{event.index}"] = event.trigger
            row[f"closure_{event.index}_row"] = event.blocked[0]
            row[f"closure_{event.index}_col"] = event.blocked[1]
        rows.append(row)
    return rows


def event_rows(scenarios):
    return [
        {
            "scenario_id": scenario.scenario_id,
            "event_index": event.index,
            "trigger_cumulative_step": event.trigger,
            "vehicle_row": event.vehicle[0],
            "vehicle_col": event.vehicle[1],
            "blocked_row": event.blocked[0],
            "blocked_col": event.blocked[1],
            "distance_before_closure": event.distance_before,
            "distance_after_closure": event.distance_after,
            "reachable_after_closure": True,
            "canonical_path_invalidated": True,
            "candidate_pool_size": event.candidate_count,
            "candidate_rank_selected": event.candidate_rank,
        }
        for scenario in scenarios
        for event in scenario.events
    ]


def git_metadata():
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
        dirty = bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"], text=True, stderr=subprocess.DEVNULL
            ).strip()
        )
        return {"git_commit": commit, "git_dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        return {"git_commit": None, "git_dirty": None}


def run_experiment(output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    existing = [output_dir / name for name in OUTPUT_FILES if (output_dir / name).exists()]
    if existing:
        raise FileExistsError(f"Tulostiedosto on jo olemassa: {existing[0]}")

    # Skenaariot validoidaan ennen yhtäkään ajoitettua suoritusta.
    scenarios, reports = generate_scenarios()
    expected_scenarios = len(get_maps()) * SCENARIOS_PER_MAP
    if len(scenarios) != expected_scenarios:
        raise RuntimeError(f"Skenaarioita löytyi {len(scenarios)}/{expected_scenarios}.")
    validation = validate_scenarios(scenarios)
    run_id = datetime.now(timezone.utc).strftime("route-search-study-%Y%m%dT%H%M%SZ")
    results = []
    event_results = []
    timing_rows = []

    for scenario in scenarios:
        for closure_count in TREATMENTS:
            timed, raw = execute_treatment(scenario, closure_count)
            timing_rows.extend({"run_identifier": run_id, **row} for row in raw)
            for algorithm in ALGORITHMS:
                work = replay_work(scenario, closure_count, algorithm)
                initial_work = work["initial"]
                replanning_work = work["events"]
                results.append(
                    build_result_row(
                        scenario, closure_count, algorithm, timed[algorithm], work, run_id
                    )
                )
                event_results.append(
                    {
                        "run_identifier": run_id,
                        "scenario_id": scenario.scenario_id,
                        "closure_count": closure_count,
                        "algorithm": algorithm,
                        "phase": "initial",
                        "event_index": 0,
                        **initial_work,
                    }
                )
                for index, metrics in enumerate(replanning_work, start=1):
                    event_results.append(
                        {
                            "run_identifier": run_id,
                            "scenario_id": scenario.scenario_id,
                            "closure_count": closure_count,
                            "algorithm": algorithm,
                            "phase": "replan",
                            "event_index": index,
                            **metrics,
                        }
                    )

    if len(results) != 2700:
        raise AssertionError(f"Tulosrivejä syntyi {len(results)}/2700.")
    write_csv(output_dir / MANIFEST_FILE, manifest_rows(scenarios))
    write_csv(output_dir / EVENTS_FILE, event_rows(scenarios))
    write_csv(output_dir / RESULTS_FILE, results)
    write_csv(output_dir / EVENT_RESULTS_FILE, event_results)
    write_csv(output_dir / TIMING_SAMPLES_FILE, timing_rows)
    metadata = {
        "experiment_version": VERSION,
        "run_identifier": run_id,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "study_population": STUDY_POPULATION,
        "master_seed": MASTER_SEED,
        "minimum_initial_distance": MINIMUM_DISTANCE,
        "candidate_limit": CANDIDATE_LIMIT,
        "base_scenarios_per_map": SCENARIOS_PER_MAP,
        "closure_treatments": list(TREATMENTS),
        "warmup_repetitions": WARMUPS,
        "measured_repetitions": REPETITIONS,
        "timer": "time.perf_counter_ns",
        "python_version": sys.version,
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "command": " ".join(sys.argv),
        "validation": validation,
        "preflight_maps": reports,
        **git_metadata(),
    }
    (output_dir / METADATA_FILE).write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description="Reitinhakualgoritmien vertailututkimus")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("preflight", help="Muodosta ja validoi 300 skenaariota")
    run = subparsers.add_parser("run", help="Aja koko ajastettu tutkimus")
    run.add_argument("--output-dir", default="output")
    run.add_argument("--enable-final-run", action="store_true")
    args = parser.parse_args()

    if args.command == "preflight":
        scenarios, reports = generate_scenarios()
        validation = validate_scenarios(scenarios)
        print(json.dumps({"scenario_count": len(scenarios), "validation": validation, "maps": reports}, indent=2))
        return
    if not args.enable_final_run:
        raise RuntimeError("Koko ajo vaatii valitsimen --enable-final-run.")
    run_experiment(Path(args.output_dir))


if __name__ == "__main__":
    main()


