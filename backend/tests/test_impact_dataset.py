import json
import tempfile
import unittest
from pathlib import Path

from dependency_analyzer import analyze_dependencies
from feature_extractor import extract_node_features
from graph_builder import build_function_graph
from impact_dataset import (
    append_examples_jsonl,
    build_pair_example,
    build_unlabeled_candidate_examples,
    load_examples_jsonl,
    validate_example,
)


class TestImpactDataset(unittest.TestCase):

    def _analysis(self):
        sources = {
            "app.py": (
                "def entry():\n"
                "    return helper()\n\n"
                "def helper():\n"
                "    return 1\n\n"
                "def unrelated():\n"
                "    return 2\n"
            )
        }
        dependencies = analyze_dependencies(sources)
        graph = build_function_graph(dependencies)
        features = extract_node_features(graph, sources)
        by_name = {node["name"]: node["id"] for node in graph["nodes"]}
        return graph, features, by_name

    def test_creates_pair_with_unknown_labels_by_default(self):
        graph, features, by_name = self._analysis()
        example = build_pair_example(
            "sample-repo", graph, features, by_name["entry"], by_name["helper"]
        )

        self.assertIsNone(example["impact_label"])
        self.assertIsNone(example["risk_label"])
        self.assertEqual(example["split_group"], "sample-repo")
        self.assertTrue(example["baseline"]["bfs_reachable"])
        self.assertTrue(validate_example(example))

    def test_candidate_pool_includes_functions_outside_bfs(self):
        graph, features, by_name = self._analysis()
        examples = build_unlabeled_candidate_examples(
            "sample-repo", graph, features, by_name["entry"]
        )

        self.assertEqual(len(examples), len(graph["nodes"]) - 1)
        unrelated = next(
            item for item in examples
            if item["candidate"]["name"] == "unrelated"
        )
        self.assertFalse(unrelated["baseline"]["bfs_reachable"])
        self.assertIsNone(unrelated["impact_label"])

    def test_known_label_requires_source_and_evidence(self):
        graph, features, by_name = self._analysis()
        with self.assertRaisesRegex(ValueError, "label_source"):
            build_pair_example(
                "sample-repo", graph, features, by_name["entry"], by_name["helper"],
                impact_label=1,
            )

        example = build_pair_example(
            "sample-repo", graph, features, by_name["entry"], by_name["helper"],
            impact_label=1,
            label_source="test_execution",
            evidence={"failed_tests": ["test_checkout_total"]},
        )
        self.assertEqual(example["impact_label"], 1)

    def test_risk_label_requires_rubric_version(self):
        graph, features, by_name = self._analysis()
        with self.assertRaisesRegex(ValueError, "risk_rubric_version"):
            build_pair_example(
                "sample-repo", graph, features, by_name["entry"], by_name["helper"],
                risk_label=2,
                label_source="manual_review",
                evidence={"review_note": "Critical payment path"},
            )

    def test_jsonl_round_trip_and_unknown_filter(self):
        graph, features, by_name = self._analysis()
        unknown = build_pair_example(
            "sample-repo", graph, features, by_name["entry"], by_name["unrelated"]
        )
        known = build_pair_example(
            "sample-repo", graph, features, by_name["entry"], by_name["helper"],
            impact_label=1,
            label_source="controlled_mutation",
            evidence={"mutation_id": "mut-001", "observed_test_change": True},
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "dataset.jsonl"
            self.assertEqual(append_examples_jsonl(path, [unknown, known]), 2)
            all_rows = load_examples_jsonl(path)
            labeled_rows = load_examples_jsonl(path, include_unknown=False)

        self.assertEqual(len(all_rows), 2)
        self.assertEqual(len(labeled_rows), 1)
        self.assertEqual(labeled_rows[0]["impact_label"], 1)

    def test_invalid_label_is_rejected(self):
        graph, features, by_name = self._analysis()
        example = build_pair_example(
            "sample-repo", graph, features, by_name["entry"], by_name["helper"]
        )
        example["impact_label"] = 3
        with self.assertRaisesRegex(ValueError, "impact_label"):
            validate_example(example)


if __name__ == "__main__":
    unittest.main()
