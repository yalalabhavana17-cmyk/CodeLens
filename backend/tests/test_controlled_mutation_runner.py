import tempfile
import unittest
from pathlib import Path

from controlled_mutation_runner import (
    _apply_text_mutation,
    run_controlled_mutation,
)


class TestControlledMutationRunner(unittest.TestCase):

    def _repo(self, root):
        repo = Path(root) / "repo"
        (repo / "tests").mkdir(parents=True)
        (repo / "app.py").write_text(
            "def calculate(value):\n    return value + 1\n",
            encoding="utf-8",
        )
        (repo / "tests" / "test_app.py").write_text(
            "import unittest\n"
            "from app import calculate\n"
            "class TestApp(unittest.TestCase):\n"
            "    def test_calculate(self):\n"
            "        self.assertEqual(calculate(1), 2)\n",
            encoding="utf-8",
        )
        return repo

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "repository-relative"):
                _apply_text_mutation(temp, "../outside.py", "x", "y")

    def test_requires_unique_text_match(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            (repo / "app.py").write_text("x = 1\nx = 1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "exactly once"):
                _apply_text_mutation(repo, "app.py", "x = 1", "x = 2")

    def test_rejects_syntax_breaking_mutation(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            (repo / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid Python syntax"):
                _apply_text_mutation(repo, "app.py", "return 1", "return (")

    def test_detects_mutant_induced_test_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = self._repo(temp)
            result = run_controlled_mutation(
                repo,
                "app.py",
                "return value + 1",
                "return value + 2",
                test_start_dir="tests",
            )

        self.assertTrue(result["comparison"]["valid_experiment"])
        self.assertEqual(
            result["comparison"]["outcome"],
            "test_regression_observed",
        )
        self.assertEqual(len(result["comparison"]["newly_failing_tests"]), 1)
        self.assertEqual(
            result["comparison"]["newly_failing_tests"],
            ["tests.test_app.TestApp.test_calculate"],
        )
        self.assertEqual(
            result["labeling_guidance"]["impact_label_for_target"],
            1,
        )
        coverage = result["function_coverage_comparison"]
        self.assertTrue(
            any(
                item.endswith("app.py::calculate::1")
                for item in coverage["functions_executed_by_newly_failing_tests"]
            )
        )
        self.assertEqual(
            coverage["newly_failing_test_ids_with_coverage"],
            result["comparison"]["newly_failing_tests"],
        )
        self.assertEqual(
            result["labeling_guidance"]["candidate_function_labels"],
            "unknown_until_reviewed_function_attribution",
        )

    def test_invalid_baseline_is_not_valid_experiment(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = self._repo(temp)
            (repo / "tests" / "test_app.py").write_text(
                "import unittest\n"
                "class TestBroken(unittest.TestCase):\n"
                "    def test_failure(self):\n"
                "        self.fail('baseline failure')\n",
                encoding="utf-8",
            )
            result = run_controlled_mutation(
                repo, "app.py", "return value + 1", "return value + 2"
            )

        self.assertFalse(result["comparison"]["valid_experiment"])
        self.assertEqual(
            result["comparison"]["outcome"],
            "invalid_baseline_or_incomplete_run",
        )


if __name__ == "__main__":
    unittest.main()
