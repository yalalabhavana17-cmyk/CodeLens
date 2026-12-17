# Controlled mutation experiments

## Safety

This harness copies the repository into temporary directories and applies one
explicit text replacement only to the mutant copy. It never edits the original
working tree. It skips common generated/dependency folders and rejects
symbolic links.

**This is not an operating-system security sandbox.** Python tests can execute
arbitrary code and may access the network, user files, credentials, or other
resources available to the current account. Run experiments only on trusted
repositories and tests. Use a disposable VM/container with restricted network
and filesystem permissions for untrusted projects.

## Current workflow

The controlled mutation runner:
1. Copies the repository to separate baseline and mutant temporary directories.
2. Applies one exact, unique text replacement to a Python file in the mutant.
3. Parses the changed file to reject syntax-invalid mutations.
4. Runs unittest discovery on the baseline and mutant copies with a timeout.
5. Compares failed/error test identifiers and reports newly failing tests.
6. Deletes both temporary copies when the experiment ends.

The runner uses only the Python standard library and does not change CodeLens
analysis endpoints or execute source during ordinary repository analysis.

## Run from the backend directory

\`\`\`python
from controlled_mutation_runner import run_controlled_mutation

result = run_controlled_mutation(
    repository_root=r"C:\\path\\to\\trusted\\python-project",
    relative_file="pricing.py",
    old_text="return subtotal + tax",
    new_text="return subtotal - tax",
    test_start_dir="tests",
    timeout_seconds=120,
)

print(result["comparison"])
\`\`\`

The old_text must occur exactly once. The mutation is deliberately explicit;
the first version does not generate mutations automatically.

## Interpreting labels

A passing baseline is required. If the baseline fails, the experiment is
invalid. A mutant-induced failure is repository-level evidence that the
mutation changed an observed test outcome.

Do not automatically assign that failure to every function on a static path,
or to any arbitrary candidate function. To label candidate pairs, the next
stage must collect per-test function coverage or execution traces for both
runs and map executed functions to stable graph node IDs. Unexecuted functions
remain unknown unless a separate, defensible observation protocol establishes
a negative label.

A mutant that leaves tests passing does not prove no impact: test coverage may
be incomplete. Keep such candidate labels unknown unless the experiment
defines and satisfies a coverage-based negative-label criterion.


## Per-test function execution coverage

Each baseline and mutant test run now uses a subprocess runner with Python's built-in tracing API. For each unittest test ID, it records project function calls as stable identifiers:

    relative_file.py::qualified_function_name::definition_line

Nested-function names are normalized to match CodeLens graph-builder IDs. The returned result includes:
- baseline.function_coverage.executed_function_ids_by_test
- mutant.function_coverage.executed_function_ids_by_test
- function_coverage_comparison.per_test
- function_coverage_comparison.functions_executed_by_newly_failing_tests

The last field is a shortlist of functions executed by tests that newly fail under the mutation. It is not a causal attribution: a test may execute many functions, and only some may contribute to the failure. Use this information with the changed-function identity, static dependency evidence, and manual review before assigning candidate labels.

This first tracer captures Python function-call execution, not line or branch coverage. It may not capture native extension internals, subprocess activity, or code executed in other processes. It also uses the current Python unittest discovery workflow; pytest-specific collection and fixtures are not supported by this runner yet.
