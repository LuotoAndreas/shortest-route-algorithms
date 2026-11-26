import hashlib
import json
import unittest

from route_search.experiment import (
    ALGORITHMS,
    TREATMENTS,
    event_rows,
    generate_scenarios,
    manifest_rows,
    replay_work,
    validate_scenarios,
)


def digest(value):
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=list,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class StudyRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenarios, cls.reports = generate_scenarios()

    def test_scenario_and_event_fingerprints_match_reference(self):
        self.assertEqual(len(self.scenarios), 300)
        self.assertEqual(sum(len(scenario.events) for scenario in self.scenarios), 1500)
        self.assertEqual(
            digest(manifest_rows(self.scenarios)),
            "d5c6b822b1c82acff82b7ea3bc649f253604c16aebfa6d09e2541bad1c9b4b55",
        )
        self.assertEqual(
            digest(event_rows(self.scenarios)),
            "b068703ef9f713580a58e23e0787076e7322978ee56d4d968bccfccfbc79cefe",
        )
        self.assertEqual(
            digest(self.reports),
            "86acbb68ab8b17ea6c1a1c5dd309688aa2a57ee99b839ac18177fc1cc265b4c7",
        )

    def test_all_scenarios_and_paths_are_valid(self):
        self.assertEqual(
            validate_scenarios(self.scenarios),
            {
                "scenarios_validated": 300,
                "graph_states_validated": 1800,
                "paths_validated": 5400,
            },
        )

    def test_all_deterministic_work_results_match_reference(self):
        results = []
        for scenario in self.scenarios:
            for closure_count in TREATMENTS:
                for algorithm in ALGORITHMS:
                    results.append(
                        (
                            scenario.scenario_id,
                            closure_count,
                            algorithm,
                            replay_work(scenario, closure_count, algorithm),
                        )
                    )
        self.assertEqual(len(results), 2700)
        self.assertEqual(
            digest(results),
            "27c374fb25fcf24d93399bd199057657fe5f2fb9fe6a2ed1bd24791927796b85",
        )


if __name__ == "__main__":
    unittest.main()
