import tempfile
import unittest
from pathlib import Path

from dependency_analyzer import analyze_dependencies
from graph_builder import build_function_graph
from mutation_experiment_workflow import run_reviewable_mutation_experiment


class TestMutationExperimentWorkflow(unittest.TestCase):
    def _repository(self, root):
        repo = Path(root) / "repo"
        (repo / "tests").mkdir(parents=True)
        app_source = (
            "def entry():\n"
            "    return helper()\n\n"
            "def helper():\n"
            "    return 1\n\n"
            "def unrelated():\n"
            "    return 9\n"
        )
        other_source = (
            "def outside_file_function():\n"
            "    return 5\n"
        )
        (repo / "app.py").write_text(app_source, encoding="utf-8")
        (repo / "other.py").write_text(other_source, encoding="utf-8")
        (repo / "tests" / "test_app.py").write_text(
            "import unittest\n"
            "from app import entry\n"
            "class TestApp(unittest.TestCase):\n"
            "    def test_entry(self):\n"
            "        self.assertEqual(entry(), 1)\n",
            encoding="utf-8",
        )
        return repo, {"app.py": app_source, "other.py": other_source}

    def test_runs_experiment_and_creates_pending_review_packet(self):
        with tempfile.TemporaryDirectory() as temp:
            repo, sources = self._repository(temp)
            graph = build_function_graph(analyze_dependencies(sources))
            target_id = next(
                node["id"] for node in graph["nodes"]
                if node["name"] == "helper"
            )
            packet_path = Path(temp) / "reviews" / "mut-001.json"
            result = run_reviewable_mutation_experiment(
                repo,
                sources,
                "app.py",
                "return 1",
                "return 2",
                repository_id="workflow-test-repo",
                experiment_id="mut-001",
                target_node_id=target_id,
                test_start_dir="tests",
                review_packet_path=packet_path,
            )

            self.assertEqual(
                result["experiment"]["comparison"]["outcome"],
                "test_regression_observed",
            )
            self.assertIsNotNone(result["review_packet"])
            self.assertTrue(packet_path.is_file())
            self.assertTrue(result["review_packet"]["source_snapshot_sha256"])
            self.assertTrue(
                all(item["impact_label"] is None
                    for item in result["review_packet"]["candidates"])
            )

    def test_rejects_stale_source_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            repo, sources = self._repository(temp)
            (repo / "app.py").write_text(
                sources["app.py"].replace("return 1", "return 3"),
                encoding="utf-8",
            )
            graph = build_function_graph(analyze_dependencies(sources))
            target_id = next(
                node["id"] for node in graph["nodes"]
                if node["name"] == "helper"
            )
            with self.assertRaisesRegex(ValueError, "does not match"):
                run_reviewable_mutation_experiment(
                    repo,
                    sources,
                    "app.py",
                    "return 1",
                    "return 2",
                    repository_id="workflow-test-repo",
                    experiment_id="mut-stale",
                    target_node_id=target_id,
                )

    def test_target_node_must_belong_to_mutated_file(self):
        with tempfile.TemporaryDirectory() as temp:
            repo, sources = self._repository(temp)
            graph = build_function_graph(analyze_dependencies(sources))
            target_id = next(
                node["id"] for node in graph["nodes"]
                if node["name"] == "outside_file_function"
            )
            with self.assertRaisesRegex(ValueError, "function in the mutated source file"):
                run_reviewable_mutation_experiment(
                    repo,
                    sources,
                    "app.py",
                    "return 1",
                    "return 2",
                    repository_id="workflow-test-repo",
                    experiment_id="mut-wrong-target",
                    target_node_id=target_id,
                )

    def test_rejects_source_map_that_does_not_match_mutation_file(self):
        with tempfile.TemporaryDirectory() as temp:
            repo, sources = self._repository(temp)
            graph = build_function_graph(analyze_dependencies(sources))
            target_id = next(
                node["id"] for node in graph["nodes"]
                if node["name"] == "helper"
            )
            with self.assertRaisesRegex(ValueError, "exactly one"):
                run_reviewable_mutation_experiment(
                    repo,
                    sources,
                    "missing.py",
                    "return 1",
                    "return 2",
                    repository_id="workflow-test-repo",
                    experiment_id="mut-002",
                    target_node_id=target_id,
                )


if __name__ == "__main__":
    unittest.main()
