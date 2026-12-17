"""Run controlled, explicit source mutations against isolated repository copies.

This is an experiment harness, not a security sandbox. Repository tests execute
arbitrary Python code and must only be run for repositories the operator trusts.
"""

import ast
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
        if status == "ok":
            passed.append(test_id.strip())
        elif status == "FAIL":
            failed.append(test_id.strip())
        elif status == "ERROR":
            errors.append(test_id.strip())
    return {
        "passed_tests": passed,
        "failed_tests": failed,
        "error_tests": errors,
    }


def _run_unittest(repository_copy, test_start_dir, pattern, timeout_seconds):
    start_path = Path(test_start_dir)
    if start_path.is_absolute() or any(part == ".." for part in start_path.parts):
        raise ValueError("test_start_dir must be repository-relative.")

    command = [
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        start_path.as_posix(),
        "-p",
        pattern,
        "-v",
    ]
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in WINDOWS_ENV_KEYS
    }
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
            "output_tail": partial[-12000:],
            "command": command,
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
                "candidate_function_labels": "unknown_without_coverage_or_trace_attribution",
                "note": (
                    "A changed test outcome is repository-level evidence. "
                    "Do not assign that impact to individual candidate functions "
                    "without coverage, execution traces, or reviewed attribution."
                ),
            },
        }
