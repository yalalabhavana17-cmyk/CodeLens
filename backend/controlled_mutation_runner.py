"""Run controlled, explicit source mutations against isolated repository copies.

This is an experiment harness, not a security sandbox. Repository tests execute
arbitrary Python code and must only be run for repositories the operator trusts.
"""

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


IGNORED_DIRECTORIES = {
    ".git", ".venv", "venv", "__pycache__", "node_modules",
    "build", "dist", ".pytest_cache", ".mypy_cache",
}
WINDOWS_ENV_KEYS = {
    "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR",
}


def _safe_relative_path(value):
    path = Path(value)
    if path.is_absolute() or not path.parts or any(
        part in {"..", ""} for part in path.parts
    ):
        raise ValueError("Mutation path must be a safe repository-relative path.")
    if path.suffix.lower() != ".py":
        raise ValueError("Controlled mutations are limited to .py files.")
    return path


def _copy_repository(source_root, destination_root):
    source_root = Path(source_root).resolve()
    if not source_root.is_dir():
        raise ValueError("repository_root must be an existing directory.")

    def ignore(directory, names):
        return {
            name for name in names
            if name in IGNORED_DIRECTORIES
        }

    # Reject symlinks instead of following them outside the repository.
    for current, dirs, files in os.walk(source_root, followlinks=False):
        dirs[:] = [name for name in dirs if name not in IGNORED_DIRECTORIES]
        for name in dirs + files:
            item = Path(current) / name
            if item.is_symlink():
                raise ValueError(
                    f"Repository contains a symbolic link: {item}. "
                    "Remove links before running this experiment."
                )

    shutil.copytree(
        source_root,
        destination_root,
        ignore=ignore,
        symlinks=True,
    )


def _apply_text_mutation(repository_copy, relative_file, old_text, new_text):
    relative_path = _safe_relative_path(relative_file)
    root = Path(repository_copy).resolve()
    target = (root / relative_path).resolve()

    if root not in target.parents:
        raise ValueError("Mutation path escapes the repository copy.")
    if not target.is_file():
        raise ValueError(f"Mutation file does not exist: {relative_file}")
    if not isinstance(old_text, str) or not old_text:
        raise ValueError("old_text must be a non-empty string.")
    if not isinstance(new_text, str):
        raise ValueError("new_text must be a string.")

    source = target.read_text(encoding="utf-8")
    occurrences = source.count(old_text)
    if occurrences != 1:
        raise ValueError(
            "Mutation must match exactly once; "
            f"found {occurrences} occurrence(s)."
        )

    mutated = source.replace(old_text, new_text, 1)
    try:
        ast.parse(mutated, filename=str(relative_path))
    except SyntaxError as exc:
        raise ValueError(
            f"Mutation creates invalid Python syntax at line {exc.lineno}: {exc.msg}"
        ) from exc

    target.write_text(mutated, encoding="utf-8")
    return {
        "file": relative_path.as_posix(),
        "replacement_count": 1,
        "syntax_valid": True,
    }


def _parse_unittest_output(output):
    passed = []
    failed = []
    errors = []
    for line in output.splitlines():
        stripped = line.strip()
        if " ... " not in stripped:
            continue
        test_id, status = stripped.rsplit(" ... ", 1)
        test_id = test_id.strip()
        # unittest's verbose runner prints both a short method name and the
        # fully-qualified ID in parentheses. Coverage uses TestCase.id(), so
        # normalize parsed outcomes to that same fully-qualified identifier.
        if " (" in test_id and test_id.endswith(")"):
            test_id = test_id.rsplit(" (", 1)[1][:-1]
        if status == "ok":
            passed.append(test_id)
        elif status == "FAIL":
            failed.append(test_id)
        elif status == "ERROR":
            errors.append(test_id)
    return {
        "passed_tests": passed,
        "failed_tests": failed,
        "error_tests": errors,
    }



TRACE_RUNNER_SCRIPT = "import json\nimport os\nimport sys\nimport unittest\nfrom pathlib import Path\n\nroot = Path(os.environ[\"CODELENS_TRACE_ROOT\"]).resolve()\nstart_dir = Path(os.environ[\"CODELENS_TRACE_START\"]).resolve()\npattern = os.environ[\"CODELENS_TRACE_PATTERN\"]\nexecuted_by_test = {}\ncurrent_test = None\ntest_functions = set()\n\nclass CoverageResult(unittest.TextTestResult):\n    def startTest(self, test):\n        global current_test, test_functions\n        current_test = test.id()\n        test_functions = set()\n        super().startTest(test)\n\n    def stopTest(self, test):\n        if current_test is not None:\n            executed_by_test[current_test] = sorted(test_functions)\n        super().stopTest(test)\n        globals()[\"current_test\"] = None\n\ndef tracer(frame, event, arg):\n    if event == \"call\" and current_test is not None:\n        code = frame.f_code\n        filename = Path(code.co_filename)\n        try:\n            relative = filename.resolve().relative_to(root).as_posix()\n        except (ValueError, OSError):\n            return tracer\n        # Keep project functions, not test functions or module-level code.\n        try:\n            filename.resolve().relative_to(start_dir)\n            is_test_code = True\n        except ValueError:\n            is_test_code = False\n        if not is_test_code and filename.suffix == \".py\":\n            qualified_name = getattr(code, \"co_qualname\", code.co_name)\n            if qualified_name != \"<module>\":\n                test_functions.add(\n                    f\"{relative}::{qualified_name}::{code.co_firstlineno}\"\n                )\n    return tracer\n\nsys.path.insert(0, str(root))\nloader = unittest.TestLoader()\nsuite = loader.discover(\n    start_dir=str(start_dir),\n    pattern=pattern,\n    top_level_dir=str(root),\n)\nrunner = unittest.TextTestRunner(stream=sys.stderr, verbosity=2, resultclass=CoverageResult)\nsys.settrace(tracer)\ntry:\n    result = runner.run(suite)\nfinally:\n    sys.settrace(None)\n\nprint(\"CODELENS_FUNCTION_COVERAGE=\" + json.dumps({\n    \"executed_function_ids_by_test\": executed_by_test,\n    \"tests_run\": result.testsRun,\n    \"failures\": len(result.failures),\n    \"errors\": len(result.errors),\n    \"successful\": result.wasSuccessful(),\n}, sort_keys=True))\nsys.exit(0 if result.wasSuccessful() else 1)\n"


def _run_unittest(repository_copy, test_start_dir, pattern, timeout_seconds):
    start_path = Path(test_start_dir)
    if start_path.is_absolute() or any(part in {"..", ""} for part in start_path.parts):
        raise ValueError("test_start_dir must be a safe repository-relative path.")

    root = Path(repository_copy).resolve()
    tests_path = (root / start_path).resolve()
    if root not in tests_path.parents or not tests_path.is_dir():
        raise ValueError("test_start_dir must identify a directory inside the repository.")

    # Python 3.13 no longer treats namespace-package test directories as
    # discoverable. Add a package marker only inside the disposable copy so
    # ordinary test folders without __init__.py can still be discovered.
    package_marker = tests_path / "__init__.py"
    if not package_marker.exists():
        package_marker.touch()

    command = [sys.executable, "-c", TRACE_RUNNER_SCRIPT]
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in WINDOWS_ENV_KEYS
    }
    env.update({
        "CODELENS_TRACE_ROOT": str(root),
        "CODELENS_TRACE_START": str(tests_path),
        "CODELENS_TRACE_PATTERN": pattern,
    })
    try:
        completed = subprocess.run(
            command,
            cwd=repository_copy,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout_seconds,
            check=False,
        )
        output = completed.stdout or ""
        parsed = _parse_unittest_output(output)
        coverage = {}
        marker = "CODELENS_FUNCTION_COVERAGE="
        for line in output.splitlines():
            if line.startswith(marker):
                try:
                    coverage = json.loads(line[len(marker):])
                except json.JSONDecodeError:
                    coverage = {}
        return {
            "status": "completed",
            "return_code": completed.returncode,
            "passed": completed.returncode == 0,
            "timed_out": False,
            "test_counts": {
                "passed": len(parsed["passed_tests"]),
                "failed": len(parsed["failed_tests"]),
                "errors": len(parsed["error_tests"]),
            },
            **parsed,
            "function_coverage": coverage,
            "output_tail": output[-12000:],
            "command": command,
        }
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        return {
            "status": "timed_out",
            "return_code": None,
            "passed": False,
            "timed_out": True,
            "test_counts": {"passed": 0, "failed": 0, "errors": 0},
            "passed_tests": [],
            "failed_tests": [],
            "error_tests": [],
            "function_coverage": {},
            "output_tail": partial[-12000:],
            "command": command,
        }




def _compare_function_coverage(
    baseline_coverage, mutant_coverage, newly_failing_tests=None
):
    """Compare test-to-function execution maps; this is execution evidence, not causality."""
    baseline_map = baseline_coverage.get("executed_function_ids_by_test", {})
    mutant_map = mutant_coverage.get("executed_function_ids_by_test", {})
    all_tests = sorted(set(baseline_map) | set(mutant_map))
    per_test = {}
    baseline_functions = set()
    mutant_functions = set()

    for test_id in all_tests:
        before = set(baseline_map.get(test_id, []))
        after = set(mutant_map.get(test_id, []))
        baseline_functions.update(before)
        mutant_functions.update(after)
        per_test[test_id] = {
            "baseline_function_ids": sorted(before),
            "mutant_function_ids": sorted(after),
            "added_function_ids": sorted(after - before),
            "removed_function_ids": sorted(before - after),
        }

    newly_failing_tests = set(newly_failing_tests or [])
    functions_in_newly_failing_tests = set()
    for test_id in newly_failing_tests:
        functions_in_newly_failing_tests.update(
            mutant_map.get(test_id, [])
        )

    return {
        "per_test": per_test,
        "functions_executed_by_newly_failing_tests": sorted(
            functions_in_newly_failing_tests
        ),
        "newly_failing_test_ids_with_coverage": sorted(
            newly_failing_tests & set(mutant_map)
        ),
        "baseline_executed_function_ids": sorted(baseline_functions),
        "mutant_executed_function_ids": sorted(mutant_functions),
        "functions_executed_in_both": sorted(baseline_functions & mutant_functions),
        "functions_only_in_baseline": sorted(baseline_functions - mutant_functions),
        "functions_only_in_mutant": sorted(mutant_functions - baseline_functions),
        "note": (
            "Execution indicates that a test ran a function; it does not by itself "
            "prove that the function caused a test regression."
        ),
    }


def run_controlled_mutation(
    repository_root,
    relative_file,
    old_text,
    new_text,
    *,
    test_start_dir="tests",
    pattern="test*.py",
    timeout_seconds=120,
):
    """Compare baseline and one explicit mutation in separate temp copies.

    A valid experiment requires a passing baseline and completed test runs.
    A mutant-induced failure is observed regression evidence, not automatic
    proof that a particular candidate function caused that regression.
    """
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive.")
    if not isinstance(pattern, str) or not pattern or Path(pattern).name != pattern:
        raise ValueError("pattern must be a non-empty filename pattern.")

    with tempfile.TemporaryDirectory(prefix="codelens_mutation_") as temp_dir:
        temp_root = Path(temp_dir)
        baseline_root = temp_root / "baseline"
        mutant_root = temp_root / "mutant"

        _copy_repository(repository_root, baseline_root)
        _copy_repository(repository_root, mutant_root)

        mutation = _apply_text_mutation(
            mutant_root, relative_file, old_text, new_text
        )

        baseline = _run_unittest(
            baseline_root, test_start_dir, pattern, timeout_seconds
        )
        mutant = _run_unittest(
            mutant_root, test_start_dir, pattern, timeout_seconds
        )

        baseline_failed = set(
            baseline["failed_tests"] + baseline["error_tests"]
        )
        mutant_failed = set(
            mutant["failed_tests"] + mutant["error_tests"]
        )
        newly_failing = sorted(mutant_failed - baseline_failed)
        recovered = sorted(baseline_failed - mutant_failed)

        valid = (
            baseline["status"] == "completed"
            and baseline["passed"]
            and mutant["status"] == "completed"
        )
        if not valid:
            outcome = "invalid_baseline_or_incomplete_run"
        elif mutant["passed"]:
            outcome = "no_test_regression_observed"
        else:
            outcome = "test_regression_observed"

        return {
            "experiment_type": "controlled_text_mutation",
            "mutation": mutation,
            "baseline": baseline,
            "mutant": mutant,
            "function_coverage_comparison": _compare_function_coverage(
                baseline.get("function_coverage", {}),
                mutant.get("function_coverage", {}),
                newly_failing,
            ),
            "comparison": {
                "outcome": outcome,
                "valid_experiment": valid,
                "newly_failing_tests": newly_failing,
                "recovered_tests": recovered,
                "baseline_passed": baseline["passed"],
                "mutant_passed": mutant["passed"],
            },
            "labeling_guidance": {
                "impact_label_for_target": (
                    1 if valid and outcome == "test_regression_observed" else None
                ),
                "candidate_function_labels": "unknown_until_reviewed_function_attribution",
                "note": (
                    "Coverage identifies functions executed by newly failing tests, "
                    "not which function caused the failure. Candidate labels remain "
                    "unknown until the changed function, execution evidence, and "
                    "static context are reviewed together."
                ),
            },
        }
