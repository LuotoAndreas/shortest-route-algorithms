"""Reitinhakututkimuksen kuvailevat ja parittaiset yhteenvedot."""

import argparse
from collections import defaultdict
import csv
from pathlib import Path
import statistics

from .experiment import ALGORITHMS, VERSION, percentile


METRICS = (
    "initial_ns_median",
    "replanning_ns_median",
    "movement_maintenance_ns_median",
    "total_online_ns_median",
    "initial_expansion_events",
    "initial_unique_expanded_cells",
    "replanning_expansion_events_total",
    "replanning_unique_expanded_cells_total",
)

TABLE_METRICS = (
    ("Alkuhaun laskenta-aika", "initial_ns_median", True, False),
    ("Uudelleenreititysten laskenta-aika", "replanning_ns_median", True, False),
    ("Kokonaislaskenta-aika", "total_online_ns_median", True, False),
    ("Alkuhaussa laajennetut solmut", "initial_expansion_events", False, False),
    ("Uudelleenreitityksissä laajennetut solmut", "replanning_expansion_events_total", False, False),
    ("Alkuhaussa tarkistetut naapurisolmut", "initial_neighbor_evaluation_events", False, False),
    ("Uudelleenreitityksissä tarkistetut naapurisolmut", "replanning_neighbor_evaluation_events_total", False, False),
    ("D* Liten liikkeenaikainen ylläpitoaika", "movement_maintenance_ns_median", True, True),
    ("Alkuperäinen reittipituus", "initial_shortest_distance_steps", False, False),
    ("Toteutunut kuljettu matka", "travelled_distance_steps", False, False),
    ("Tiesulkujen aiheuttama lisämatka", "excess_distance_steps", False, False),
)


def describe(values):
    median = statistics.median(values)
    q1 = percentile(values, 0.25)
    q3 = percentile(values, 0.75)
    return {
        "n": len(values),
        "mean": statistics.mean(values),
        "standard_deviation": statistics.stdev(values) if len(values) > 1 else 0.0,
        "median": median,
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
        "mad": statistics.median(abs(value - median) for value in values),
        "p05": percentile(values, 0.05),
        "p95": percentile(values, 0.95),
        "minimum": min(values),
        "maximum": max(values),
    }


def validate(rows):
    if not rows or any(row.get("experiment_version") != VERSION for row in rows):
        raise ValueError(f"Tiedosto ei ole version {VERSION} tulosaineisto.")
    required = {
        "scenario_id", "map_name", "closure_count", "algorithm",
        "travelled_distance_steps", "excess_distance_steps", *METRICS,
    }
    if required - set(rows[0]):
        raise ValueError(f"Puuttuvat sarakkeet: {sorted(required - set(rows[0]))}")
    groups = defaultdict(list)
    for row in rows:
        groups[(row["scenario_id"], row["closure_count"])].append(row)
    if len(rows) != 2700 or len(groups) != 900:
        raise ValueError(f"Odotettiin 2700 riviä ja 900 käsittelyä, saatiin {len(rows)} ja {len(groups)}.")
    for key, group in groups.items():
        if {row["algorithm"] for row in group} != set(ALGORITHMS):
            raise ValueError(f"Algoritmit puuttuvat käsittelystä {key}.")
        distances = {(row["travelled_distance_steps"], row["excess_distance_steps"]) for row in group}
        if len(distances) != 1:
            raise ValueError(f"Algoritmien etäisyydet eroavat käsittelyssä {key}.")


def descriptive(rows):
    output = []
    specifications = (
        ("algorithm_by_closure_count", lambda row: (row["closure_count"], row["algorithm"])),
        ("map_algorithm_by_closure_count", lambda row: (row["map_name"], row["closure_count"], row["algorithm"])),
    )
    for group_name, key_function in specifications:
        groups = defaultdict(list)
        for row in rows:
            groups[key_function(row)].append(row)
        for key, group in sorted(groups.items(), key=lambda item: tuple(str(value) for value in item[0])):
            for metric in METRICS:
                output.append(
                    {
                        "group": group_name,
                        "map_name": key[0] if group_name.startswith("map_") else "",
                        "closure_count": key[-2],
                        "algorithm": key[-1],
                        "metric": metric,
                        **describe([float(row[metric]) for row in group]),
                    }
                )
    return output


def paired(rows):
    treatments = defaultdict(dict)
    for row in rows:
        treatments[(row["scenario_id"], row["closure_count"])][row["algorithm"]] = row
    comparisons = (("A*", "Dijkstra"), ("D* Lite", "Dijkstra"), ("D* Lite", "A*"))
    output = []
    for closure_count in ("1", "3", "5"):
        groups = [group for (_, count), group in treatments.items() if count == closure_count]
        for first, second in comparisons:
            for metric in METRICS:
                differences = [float(group[first][metric]) - float(group[second][metric]) for group in groups]
                output.append(
                    {
                        "closure_count": closure_count,
                        "comparison": f"{first} minus {second}",
                        "metric": metric,
                        **describe(differences),
                    }
                )
    return output


def write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def print_result_tables(rows, summary_rows):
    """Tulostaa algoritmi- ja tiesulkukohtaiset päätulokset."""
    statistics_by_key = {
        (row["closure_count"], row["algorithm"], row["metric"]): row
        for row in summary_rows
        if row["group"] == "algorithm_by_closure_count"
    }
    groups = defaultdict(list)
    for row in rows:
        groups[(row["closure_count"], row["algorithm"])].append(row)

    for (closure_count, algorithm), group in groups.items():
        for _, metric, _, _ in TABLE_METRICS:
            key = (closure_count, algorithm, metric)
            if key not in statistics_by_key:
                statistics_by_key[key] = describe([float(row[metric]) for row in group])

    for title, metric, milliseconds, dstar_only in TABLE_METRICS:
        unit = " (ms)" if milliseconds else ""
        print(f"\n{title}{unit}")
        print(f"{'Tiesulut':>8}  {'Algoritmi':<10}  {'Mediaani':>12}  {'Q1':>12}  {'Q3':>12}  {'n':>5}")
        print("-" * 69)
        for closure_count in ("1", "3", "5"):
            for algorithm in ALGORITHMS:
                if dstar_only and algorithm != "D* Lite":
                    continue
                result = statistics_by_key[(closure_count, algorithm, metric)]
                divisor = 1_000_000 if milliseconds else 1
                decimals = 3 if milliseconds else 2
                values = [result[name] / divisor for name in ("median", "q1", "q3")]
                formatted = [f"{value:.{decimals}f}" for value in values]
                print(
                    f"{closure_count:>8}  {algorithm:<10}  {formatted[0]:>12}  "
                    f"{formatted[1]:>12}  {formatted[2]:>12}  {result['n']:>5}"
                )


def main():
    parser = argparse.ArgumentParser(description="Tiivistä reitinhakututkimuksen tulokset")
    parser.add_argument("input", nargs="?", default="output/experiment_results.csv")
    parser.add_argument("--descriptive-output", default="output/experiment_summary.csv")
    parser.add_argument("--paired-output", default="output/algorithm_comparisons.csv")
    args = parser.parse_args()
    with Path(args.input).open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    validate(rows)
    summary_rows = descriptive(rows)
    comparison_rows = paired(rows)
    write(Path(args.descriptive_output), summary_rows)
    write(Path(args.paired_output), comparison_rows)
    print_result_tables(rows, summary_rows)


if __name__ == "__main__":
    main()


