import unittest

from attribution_review import (
    adjudicate_candidate,
    build_attribution_review,
)
from dependency_analyzer import analyze_dependencies
from feature_extractor import extract_node_features
from graph_builder import build_function_graph


class TestAttributionReview(unittest.TestCase):
    def _analysis(self):
        sources = {
            "app.py": (
                "def entry():\n"
                "    return wrapper()\n\n"
                "def wrapper():\n"
                "    return helper()\n\n"
                "def helper():\n"
                "    return 1\n\n"
                "def unrelated():\n"
                "    return 2\n"
            )
        }
        graph = build_function_graph(analyze_dependencies(sources))
        features = extract_node_features(graph, sources)
        by_name = {node["name"]: node["id"] for node in graph["nodes"]}
        return graph, features, by_name

    def _experiment(self, graph, target_id):
        return {
            "comparison": {
                "valid_experiment": True,
                "outcome": "test_regression_observed",
                "newly_failing_tests": ["tests.test_app.TestApp.test_entry"],
            },
            "baseline": {"status": "completed"},
            "mutant": {"status": "completed"},
            "function_coverage_comparison": {
                "functions_executed_by_newly_failing_tests": [
                    node["id"] for node in graph["nodes"]
                    if node["name"] == "helper"
                ]
            },
        }

    def test_review_packet_includes_all_candidates_and_keeps_labels_unknown(self):
        graph, features, by_name = self._analysis()
        # entry() calls helper(), so helper is the target and entry is its
        # statically confirmed caller.
        experiment = self._experiment(graph, by_name["helper"])
        experiment["function_coverage_comparison"][
            "functions_executed_by_newly_failing_tests"
        ] = [by_name["entry"], by_name["helper"]]
        packet = build_attribution_review(
            experiment,
            "repo-a", "mut-001", graph, by_name["helper"],
        )
        self.assertEqual(len(packet["candidates"]), len(graph["nodes"]) - 1)
        entry = next(x for x in packet["candidates"]
                     if x["candidate_node_id"] == by_name["entry"])
        unrelated = next(x for x in packet["candidates"]
                         if x["candidate_node_id"] == by_name["unrelated"])
        self.assertTrue(entry["executed_by_newly_failing_test"])
        self.assertTrue(entry["static_bfs_reachable"])
        wrapper = next(
            x for x in packet["candidates"]
            if x["candidate_node_id"] == by_name["wrapper"]
        )
        self.assertTrue(wrapper["static_bfs_reachable"])
        self.assertFalse(unrelated["static_bfs_reachable"])
        self.assertFalse(unrelated["executed_by_newly_failing_test"])
        self.assertIsNone(entry["impact_label"])
        self.assertEqual(unrelated["review_status"], "pending")

    def test_unexecuted_candidate_is_not_automatically_negative(self):
        graph, features, by_name = self._analysis()
        packet = build_attribution_review(
            self._experiment(graph, by_name["entry"]),
            "repo-a", "mut-001", graph, by_name["entry"],
        )
        with self.assertRaisesRegex(ValueError, "negative_observation_protocol"):
            adjudicate_candidate(
                packet, graph, features, by_name["unrelated"],
                impact_label=0, reviewer="reviewer-1",
                rationale="Not observed in this experiment.",
                evidence={"reviewed": True},
            )

    def test_positive_label_requires_explicit_review_and_evidence(self):
        graph, features, by_name = self._analysis()
        packet = build_attribution_review(
            self._experiment(graph, by_name["entry"]),
            "repo-a", "mut-001", graph, by_name["entry"],
        )
        example = adjudicate_candidate(
            packet, graph, features, by_name["helper"],
            impact_label=1, reviewer="reviewer-1",
            rationale="The changed helper return value caused this assertion to fail.",
            evidence={"failed_assertion": "expected 2, observed 3"},
        )
        self.assertEqual(example["impact_label"], 1)
        self.assertEqual(example["label_source"], "manual_review")
        reviewed_helper = next(
            item for item in packet["candidates"]
            if item["candidate_node_id"] == by_name["helper"]
        )
        still_pending = next(
            item for item in packet["candidates"]
            if item["candidate_node_id"] == by_name["unrelated"]
        )
        self.assertEqual(reviewed_helper["review_status"], "adjudicated")
        self.assertEqual(reviewed_helper["impact_label"], 1)
        self.assertEqual(still_pending["review_status"], "pending")
        self.assertIsNone(still_pending["impact_label"])

    def test_negative_label_requires_explicit_protocol(self):
        graph, features, by_name = self._analysis()
        packet = build_attribution_review(
            self._experiment(graph, by_name["entry"]),
            "repo-a", "mut-001", graph, by_name["entry"],
        )
        example = adjudicate_candidate(
            packet, graph, features, by_name["unrelated"],
            impact_label=0, reviewer="reviewer-1",
            rationale="Candidate was evaluated under the stated complete test protocol.",
            evidence={"test_scope": "full unittest suite"},
            negative_observation_protocol=(
                "All repository tests passed in baseline and mutant runs; "
                "the candidate was not executed by any test in the declared suite."
            ),
        )
        self.assertEqual(example["impact_label"], 0)
        self.assertIn(
            "negative_observation_protocol", example["evidence"]
        )

    def test_excludes_test_functions_and_reports_target_execution(self):
        sources = {
            "app.py": (
                "def entry():\n"
                "    return helper()\n\n"
                "def helper():\n"
                "    return 1\n"
            ),
            "tests/test_app.py": (
                "from app import entry\n"
                "def test_entry():\n"
                "    return entry()\n"
            ),
        }
        graph = build_function_graph(analyze_dependencies(sources))
        by_name = {
            node["name"]: node["id"]
            for node in graph["nodes"]
        }
        test_node = next(
            node for node in graph["nodes"]
            if node["file"] == "tests/test_app.py"
        )
        experiment = self._experiment(graph, by_name["entry"])
        experiment["function_coverage_comparison"][
            "functions_executed_by_newly_failing_tests"
        ] = [
            by_name["entry"],
            by_name["helper"],
            test_node["id"],
        ]

        packet = build_attribution_review(
            experiment,
            "repo-a",
            "mut-002",
            graph,
            by_name["entry"],
            excluded_file_prefixes=("tests",),
        )

        self.assertTrue(packet["target_executed_by_newly_failing_test"])
        self.assertEqual(packet["excluded_candidate_file_prefixes"], ["tests"])
        self.assertTrue(all(
            not item["candidate"]["file"].startswith("tests/")
            for item in packet["candidates"]
        ))
        helper = next(
            item for item in packet["candidates"]
            if item["candidate_node_id"] == by_name["helper"]
        )
        self.assertTrue(helper["executed_by_newly_failing_test"])

    def test_maps_nested_runtime_qualname_to_ast_graph_node(self):
        sources = {
            "app.py": (
                "def entry():\n"
                "    return wrapper()\n\n"
                "def wrapper():\n"
                "    def nested():\n"
                "        return helper()\n"
                "    return nested()\n\n"
                "def helper():\n"
                "    return 1\n"
            )
        }
        graph = build_function_graph(analyze_dependencies(sources))
        by_name = {
            node["name"]: node["id"]
            for node in graph["nodes"]
        }
        nested_node = next(
            node for node in graph["nodes"]
            if node["qualified_name"] == "wrapper.nested"
        )
        experiment = self._experiment(graph, by_name["helper"])
        experiment["function_coverage_comparison"][
            "functions_executed_by_newly_failing_tests"
        ] = [
            "app.py::wrapper.<locals>.nested::5"
        ]

        packet = build_attribution_review(
            experiment,
            "repo-a",
            "mut-nested",
            graph,
            by_name["helper"],
        )

        nested_candidate = next(
            item for item in packet["candidates"]
            if item["candidate_node_id"] == nested_node["id"]
        )
        self.assertTrue(nested_candidate["executed_by_newly_failing_test"])

    def test_rejects_invalid_experiment(self):
        graph, features, by_name = self._analysis()
        result = self._experiment(graph, by_name["entry"])
        result["comparison"]["valid_experiment"] = False
        with self.assertRaisesRegex(ValueError, "invalid or incomplete"):
            build_attribution_review(
                result, "repo-a", "mut-001", graph, by_name["entry"]
            )


if __name__ == "__main__":
    unittest.main()
